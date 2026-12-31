"""Unit tests for Phase 5 features: recovery, OAuth URL, pitch sharing, reports, admin analytics."""
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi import HTTPException

from backend import accounts
from backend.intelligence import follow_up_questions, generate_pitch
from backend.matching import rank_matches


FOUNDER = {"id": str(uuid4()), "role": "Founder", "status": "approved", "sector": "AgriTech", "stage": "Seed", "location": "Delhi", "amount": 50, "name": "FarmA"}
INVESTOR = {"id": str(uuid4()), "role": "Investor", "status": "approved", "sector": "AgriTech", "stage": "Seed", "location": "Delhi", "amount": 30, "minimum_amount": 10, "name": "FundA"}
ADMIN = {"id": str(uuid4()), "token": "tok", "email": "admin@example.com", "admin": True}
FOUNDER_USER = {"id": FOUNDER["id"], "token": "tok", "email": "f@example.com", "admin": False}
INVESTOR_USER = {"id": INVESTOR["id"], "token": "tok", "email": "i@example.com", "admin": False}


class Phase5Tests(unittest.TestCase):
    def test_follow_up_questions_detect_missing_fields(self):
        qs = follow_up_questions("We build solar irrigation pumps.")
        self.assertGreaterEqual(len(qs), 4)
        self.assertTrue(any("funding" in q.casefold() for q in qs))

    def test_generate_pitch_template_includes_follow_ups(self):
        with patch.dict("os.environ", {"GEMINI_API_KEY": ""}):
            res = generate_pitch("Solar pump startup in Jaipur.")
        self.assertEqual(res["mode"], "local template")
        self.assertIn("follow_up_questions", res)
        self.assertGreater(len(res["follow_up_questions"]), 0)

    def test_matching_reports_funding_gap(self):
        ranked = rank_matches(FOUNDER, [INVESTOR])
        self.assertEqual(len(ranked), 1)
        self.assertFalse(ranked[0]["funding_compatible"])
        self.assertEqual(ranked[0]["funding_gap"], 20.0)
        self.assertIn("above max ticket", ranked[0]["funding_note"])

    def test_oauth_google_url(self):
        with patch.dict("os.environ", {"SUPABASE_URL": "https://demo.supabase.co", "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_123"}):
            res = accounts.oauth_google(redirect_to="http://localhost:8501")
        self.assertEqual(res["provider"], "google")
        self.assertTrue(res["url"].startswith("https://demo.supabase.co/auth/v1/authorize?"))
        self.assertIn("provider=google", res["url"])

    def test_recover_and_resend(self):
        with patch.object(accounts, "config", return_value={"enabled": True}), patch.object(accounts, "call", return_value={}):
            r1 = accounts.recover_password(accounts.EmailOnly(email="user@example.com"))
            r2 = accounts.resend_confirmation(accounts.EmailOnly(email="user@example.com"))
        self.assertTrue(r1["ok"])
        self.assertTrue(r2["ok"])

    def test_share_pitch_requires_approved_founder_and_accepted_connection(self):
        cid = uuid4()
        with patch.object(accounts, "own_profile", return_value=FOUNDER), \
             patch.object(accounts, "table", return_value=[{"id": str(cid), "founder_id": FOUNDER["id"], "investor_id": INVESTOR["id"], "status": "pending"}]):
            with self.assertRaises(HTTPException) as ctx:
                accounts.share_pitch(cid, accounts.SharedPitchInput(title="Deck", content="Hello"), FOUNDER_USER)
            self.assertEqual(ctx.exception.status_code, 404)

    def test_submit_report_blocks_self_and_admin(self):
        with self.assertRaises(HTTPException) as ctx:
            accounts.submit_report(accounts.ReportInput(target_id=FOUNDER["id"], reason="spam"), FOUNDER_USER)
        self.assertEqual(ctx.exception.status_code, 400)
        with self.assertRaises(HTTPException) as ctx2:
            accounts.submit_report(accounts.ReportInput(target_id=INVESTOR["id"], reason="spam"), ADMIN)
        self.assertEqual(ctx2.exception.status_code, 403)

    def test_admin_analytics_and_reports_require_admin(self):
        with self.assertRaises(HTTPException) as ctx:
            accounts.admin_analytics(FOUNDER_USER)
        self.assertEqual(ctx.exception.status_code, 403)
        with patch.object(accounts, "table", side_effect=[
            [{"role": "Founder", "status": "approved"}, {"role": "Investor", "status": "pending"}],
            [{"status": "open"}, {"status": "reviewed"}],
        ]):
            stats = accounts.admin_analytics(ADMIN)
        self.assertEqual(stats["profiles_total"], 2)
        self.assertEqual(stats["founders"], 1)
        self.assertEqual(stats["investors"], 1)
        self.assertEqual(stats["open_reports"], 1)


if __name__ == "__main__":
    unittest.main()
