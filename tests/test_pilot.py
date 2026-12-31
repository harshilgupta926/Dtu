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
