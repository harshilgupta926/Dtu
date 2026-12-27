import unittest
from unittest.mock import patch
from uuid import UUID
from fastapi import HTTPException
from pydantic import ValidationError
from backend import accounts
from backend.matching import rank_matches

F = "f4000000-0000-4000-8000-000000000001"
I = "f4000000-0000-4000-8000-000000000002"
C = "f4000000-0000-4000-8000-000000000010"
FOUNDER = dict(id=F, role="Founder", name="Farm", sector="Agriculture", location="Jaipur", stage="Seed", amount=25, status="approved", description="Irrigation")
INVESTOR = dict(id=I, role="Investor", name="Capital", sector="Agriculture", location="Remote", stage="Seed", amount=50, minimum_amount=10, status="approved", description="Farms")
USER = dict(id=F, admin=False, token="test", email="founder@example.invalid")
ROW = dict(id=C, founder_id=F, investor_id=I, requester_id=F, status="pending")


class Phase4Tests(unittest.TestCase):
    def test_two_sided_score(self):
        for p, q in [(FOUNDER,INVESTOR),(INVESTOR,FOUNDER)]:
            result = rank_matches(p,[q])[0]
            self.assertEqual(result["score"],87.5)
            self.assertTrue(result["funding_compatible"])

    def test_funding_rank_and_review_filter(self):
        bad = dict(INVESTOR,id="bad",location="Jaipur",minimum_amount=30)
        pending = dict(INVESTOR,id="pending",status="pending")
        results = rank_matches(FOUNDER,[bad,FOUNDER,pending,INVESTOR])
        self.assertEqual([r["profile"]["id"] for r in results],[I,"bad"])
        self.assertFalse(results[1]["funding_compatible"])
        self.assertEqual(results[1]["score"],100)

    def test_ticket_range_validation(self):
        values = {k:v for k,v in INVESTOR.items() if k not in ("id","status")}
        with self.assertRaises(ValidationError):
            accounts.Profile(**dict(values,minimum_amount=60))

    def test_sender_cannot_accept(self):
        with patch.object(accounts,"table",return_value=[ROW]) as t:
            with self.assertRaises(HTTPException) as e:
                accounts.change_connection(UUID(C),accounts.ConnectionAction(status="accepted"),USER)
            self.assertEqual(e.exception.status_code,409)
            self.assertEqual(t.call_count,1)

    def test_recipient_can_accept(self):
        with patch.object(accounts,"table",side_effect=[[ROW],[dict(ROW,status="accepted")]]) as t, patch.object(accounts,"contact",return_value={"email":"investor@example.invalid"}):
            self.assertEqual(accounts.change_connection(UUID(C),accounts.ConnectionAction(status="accepted"),dict(USER,id=I)),{"ok":True})
            self.assertEqual(t.call_args.kwargs["params"]["status"],"eq.pending")

    def test_recipient_without_consent_denied(self):
        with patch.object(accounts,"table",return_value=[ROW]),patch.object(accounts,"contact",return_value=None):
            with self.assertRaises(HTTPException):
                accounts.change_connection(UUID(C),accounts.ConnectionAction(status="accepted"),dict(USER,id=I))

    def test_pending_contact_never_in_response(self):
        with patch.object(accounts,"table",side_effect=[[ROW],[{"user_id":I,"email":"secret@example.invalid"}]]),patch.object(accounts,"directory",return_value=[INVESTOR]):
            self.assertIsNone(accounts.connections(USER)[0]["contact_email"])

    def test_accepted_contact_and_unavailable_profile(self):
        for peers, expected in [([INVESTOR],"peer@example.invalid"),([],None)]:
            with patch.object(accounts,"table",side_effect=[[dict(ROW,status="accepted")],[{"user_id":I,"email":"peer@example.invalid"}]]),patch.object(accounts,"directory",return_value=peers):
                self.assertEqual(accounts.connections(USER)[0]["contact_email"],expected)

    def test_request_binds_participants(self):
        with patch.object(accounts,"own_profile",return_value=FOUNDER),patch.object(accounts,"directory",return_value=[INVESTOR]),patch.object(accounts,"contact",return_value={"email":USER["email"]}),patch.object(accounts,"table") as t:
            accounts.request_connection(UUID(I),USER)
            self.assertEqual(t.call_args.kwargs["json"],{"founder_id":F,"investor_id":I,"requester_id":F})

    def test_no_admin_connection_access(self):
        with patch.object(accounts,"table") as t:
            with self.assertRaises(HTTPException):
                accounts.connections(dict(USER,admin=True))
            t.assert_not_called()
