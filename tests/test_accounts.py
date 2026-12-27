import unittest
from unittest.mock import patch
from uuid import UUID
from fastapi import HTTPException
from pydantic import ValidationError
from backend import accounts

UID = "e3e33333-0000-4000-8000-000000000001"
USER = {"id": UID, "token": "test", "admin": False}
PROFILE = dict(role="Founder",name="Farm",sector="Agriculture",location="Jaipur",stage="Seed",amount=25,description="Test")

class AccountTests(unittest.TestCase):
    def test_auth_required(self):
        with self.assertRaises(HTTPException) as e:
            accounts.identity("")
        self.assertEqual(e.exception.status_code, 401)

    def test_user_metadata_not_admin(self):
        with patch.object(accounts,"call",return_value={"id":UID,"email_confirmed_at":"today","user_metadata":{"founderlink_admin":True}}):
            self.assertFalse(accounts.identity("Bearer token")["admin"])

    def test_confirmed_admin(self):
        with patch.object(accounts,"call",return_value={"id":UID,"email_confirmed_at":"today","app_metadata":{"founderlink_admin":True}}):
            self.assertTrue(accounts.identity("Bearer token")["admin"])

    def test_unconfirmed_denied(self):
        with patch.object(accounts,"call",return_value={"id":UID}):
            with self.assertRaises(HTTPException) as e:
                accounts.identity("Bearer token")
            self.assertEqual(e.exception.status_code,403)

    def test_no_status_or_admin_in_signup_profile(self):
        with self.assertRaises(ValidationError):
            accounts.Profile(**PROFILE,status="approved")
        with self.assertRaises(ValidationError):
            accounts.Profile(**{**PROFILE,"role":"Admin"})

    def test_profile_edit_cannot_change_role(self):
        with patch.object(accounts,"own_profile",return_value=PROFILE):
            with self.assertRaises(HTTPException):
                accounts.profile(accounts.Profile(**{**PROFILE,"role":"Investor"}),USER)

    def test_create_profile_binds_owner(self):
        with patch.object(accounts,"own_profile",side_effect=[None,PROFILE]),patch.object(accounts,"table") as table:
            accounts.profile(accounts.Profile(**PROFILE),USER)
            self.assertEqual(table.call_args.kwargs["json"]["id"],UID)
            self.assertNotIn("status",table.call_args.kwargs["json"])

    def test_review_requires_admin(self):
        with patch.object(accounts,"table") as table:
            with self.assertRaises(HTTPException):
                accounts.reviews(USER)
            table.assert_not_called()

    def test_review_revision(self):
        with patch.object(accounts,"table",return_value=[]) as table:
            with self.assertRaises(HTTPException) as e:
                accounts.review(UUID(UID),accounts.Review(status="approved",revision=UUID(UID)),{**USER,"admin":True})
            self.assertEqual(e.exception.status_code,409)
            self.assertEqual(table.call_args.kwargs["params"]["revision"],"eq."+UID)

    def test_draft_owner_binding(self):
        with patch.object(accounts,"own_profile",return_value=PROFILE),patch.object(accounts,"table") as table:
            accounts.save_draft(accounts.Draft(source="idea",draft="draft"),USER)
            self.assertEqual(table.call_args.kwargs["json"]["user_id"],UID)

    def test_investor_cannot_save_pitch(self):
        with patch.object(accounts,"own_profile",return_value={"role":"Investor"}):
            with self.assertRaises(HTTPException):
                accounts.save_draft(accounts.Draft(source="",draft="test"),USER)

    def test_private_shortlist_owner_filter(self):
        with patch.object(accounts,"table") as table:
            accounts.remove_shortlist(UUID(UID),USER)
            self.assertEqual(table.call_args.kwargs["params"]["user_id"],"eq."+UID)

    def test_no_service_key(self):
        with patch.object(accounts,"settings",return_value=("https://example.invalid","sb_secret_test")):
            self.assertFalse(accounts.config()["enabled"])
            with self.assertRaises(HTTPException):
                accounts.call("GET","/rest/v1/fl_profiles")

if __name__ == "__main__":
    unittest.main()
