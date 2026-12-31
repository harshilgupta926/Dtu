import unittest
from unittest.mock import patch
from uuid import UUID
from io import BytesIO

from fastapi import HTTPException
from pydantic import ValidationError
from backend import pilot
from frontend.pitch_inputs import extract_document

ID = "e3e33333-0000-4000-8000-000000000001"
OTHER = "e3e33333-0000-4000-8000-000000000002"
USER = {"id":ID,"token":"test","admin":False}


class PilotTests(unittest.TestCase):
    def test_generation_defaults_to_private_local_template(self):
        with patch.object(pilot,"own_profile",return_value={"role":"Founder"}), patch.object(pilot,"generate_pitch") as ai:
            result = pilot.pitch(pilot.LivePitch(text="Farm idea"),USER)
            self.assertEqual(result["mode"],"local template")
            self.assertIn("Farm idea",result["pitch"])
            ai.assert_not_called()

    def test_generation_requires_founder(self):
        with patch.object(pilot,"own_profile",return_value={"role":"Investor"}):
            with self.assertRaises(HTTPException) as ctx:
                pilot.pitch(pilot.LivePitch(text="test",use_ai=True),USER)
            self.assertEqual(ctx.exception.status_code,403)

    def test_gemini_requires_explicit_opt_in(self):
        with patch.object(pilot,"own_profile",return_value={"role":"Founder"}), patch.object(pilot,"generate_pitch",return_value={"mode":"Gemini","pitch":"Draft"}) as ai:
            self.assertEqual(pilot.pitch(pilot.LivePitch(text="test",use_ai=True),USER)["mode"],"Gemini")
            ai.assert_called_once_with("test")

    def test_only_accepted_founder_shares(self):
        for row in ({"founder_id":OTHER,"status":"accepted"},{"founder_id":ID,"status":"pending"}):
            with patch.object(pilot,"table",return_value=[row]) as db:
                with self.assertRaises(HTTPException):
                    pilot.share(UUID(OTHER),pilot.Share(brief="Summary"),USER)
                self.assertEqual(db.call_count,1)
        with patch.object(pilot,"table",side_effect=[[{"founder_id":ID,"status":"accepted"}],None]) as db:
            pilot.share(UUID(OTHER),pilot.Share(brief="Summary"),USER)
            self.assertEqual(db.call_args.kwargs["json"],{"connection_id":OTHER,"brief":"Summary"})

    def test_cannot_delete_other_founders_pitch(self):
        with patch.object(pilot,"table",return_value=[{"founder_id":OTHER}]) as db:
            with self.assertRaises(HTTPException):
                pilot.unshare(UUID(OTHER),USER)
            self.assertEqual(db.call_count,1)

    def test_report_target_owner_and_reviewer_boundaries(self):
        with patch.object(pilot,"own_profile",return_value={"role":"Founder"}),patch.object(pilot,"table") as db:
            pilot.report(UUID(OTHER),pilot.Report(reason="Spam",details="Repeated spam"),USER)
            self.assertEqual(db.call_args.kwargs["json"]["reporter_id"],ID)
            with self.assertRaises(HTTPException):
                pilot.report(UUID(ID),pilot.Report(reason="Spam",details="Self"),USER)
            with self.assertRaises(HTTPException):
                pilot.resolve(UUID(OTHER),pilot.Resolution(status="resolved"),USER)
            with self.assertRaises(HTTPException):
                pilot.hide_profile(UUID(OTHER),USER)
            self.assertEqual(db.call_count,1)

    def test_invalid_payloads(self):
        for value in (" ","x"*5001):
            with self.assertRaises(ValidationError):
                pilot.Share(brief=value)
        with self.assertRaises(ValidationError):
            pilot.Report(reason="Spam",details="abc",status="resolved")

    def test_pptx_extraction_and_limits(self):
        from pptx import Presentation
        deck = Presentation()
        slide = deck.slides.add_slide(deck.slide_layouts[0])
        slide.shapes.title.text = "Test startup"
        output = BytesIO()
        deck.save(output)
        self.assertIn("Test startup",extract_document("test.pptx",output.getvalue()))
        with self.assertRaises(ValueError):
            extract_document("test.zip",b"x")
        with self.assertRaises(ValueError):
            extract_document("test.pdf",b"x"*(10*1024*1024+1))

    def test_follow_up_questions_and_funding_gap(self):
        from backend.intelligence import follow_up_questions
        from backend.matching import rank_matches
        qs = follow_up_questions("We build solar pumps for farmers.")
        self.assertTrue(any("funding" in q.casefold() for q in qs))
        founder = {"id": ID, "role": "Founder", "status": "approved", "sector": "Agri", "stage": "Seed", "location": "Delhi", "amount": 50, "name": "FarmA"}
        investor = {"id": OTHER, "role": "Investor", "status": "approved", "sector": "Agri", "stage": "Seed", "location": "Delhi", "amount": 30, "minimum_amount": 10, "name": "FundA"}
        ranked = rank_matches(founder, [investor])
        self.assertFalse(ranked[0]["funding_compatible"])
        self.assertEqual(ranked[0]["funding_gap"], 20.0)
        self.assertIn("above max ticket", ranked[0]["funding_note"])

    def test_auth_recovery_resend_and_oauth_url(self):
        from backend import accounts
        with patch.dict("os.environ", {"SUPABASE_URL": "https://demo.supabase.co", "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_123"}):
            oauth = accounts.oauth_google(redirect_to="http://localhost:8501")
        self.assertEqual(oauth["provider"], "google")
        self.assertIn("provider=google", oauth["url"])
        with patch.object(accounts, "config", return_value={"enabled": True}), patch.object(accounts, "call", return_value={}):
            self.assertTrue(accounts.recover_password(accounts.EmailOnly(email="user@example.com"))["ok"])
            self.assertTrue(accounts.resend_confirmation(accounts.EmailOnly(email="user@example.com"))["ok"])

    def test_admin_analytics_requires_admin(self):
        with self.assertRaises(HTTPException) as ctx:
            pilot.admin_analytics(USER)
        self.assertEqual(ctx.exception.status_code, 403)
        admin = {"id": ID, "token": "test", "admin": True}
        with patch.object(pilot, "table", side_effect=[
            [{"role": "Founder", "status": "approved"}, {"role": "Investor", "status": "pending"}],
            [{"status": "pending"}, {"status": "resolved"}],
        ]):
            stats = pilot.admin_analytics(admin)
        self.assertEqual(stats["profiles_total"], 2)
        self.assertEqual(stats["pending_reports"], 1)
