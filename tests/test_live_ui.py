import unittest
from pathlib import Path
from unittest.mock import patch
from streamlit.testing.v1 import AppTest

P = Path(__file__).resolve().parents[1] / "frontend/app.py"

class LiveUITests(unittest.TestCase):
    def test_login_page(self):
        with patch("frontend.live.api", return_value={"enabled":True}):
            a = AppTest.from_file(str(P))
            a.session_state["live_workspace"] = True
            a.run()
            self.assertFalse(a.exception)
            self.assertTrue(any(w.label == "Email" for w in a.text_input))
            self.assertTrue(any(w.label == "Sign in" for w in a.button))

    def test_missing_config(self):
        with patch("frontend.live.api", return_value={"enabled":False}):
            a = AppTest.from_file(str(P))
            a.session_state["live_workspace"] = True
            a.run()
            self.assertFalse(a.exception)
            self.assertTrue(any("SUPABASE_URL" in x.value for x in a.info))

    def test_register_validation(self):
        with patch("frontend.live.api", return_value={"enabled":True}) as api:
            a = AppTest.from_file(str(P))
            a.session_state["live_workspace"] = True
            a.run()
            a.radio[0].set_value("Register").run()
            a.text_input[0].set_value("example@example.invalid")
            a.text_input[1].set_value("short")
            next(b for b in a.button if b.label == "Register").click().run()
            self.assertFalse(a.exception)
            self.assertTrue(any("8 characters" in e.value for e in a.error))
            self.assertFalse(any(c.args[1] == "POST" for c in api.call_args_list))

    def test_profile_and_pitch(self):
        import time
        profile = dict(id="founder1", role="Founder", name="Farm", sector="Agriculture",
                       location="Jaipur", stage="Seed", amount=25, description="Irrigation", status="pending")
        def reply(base, method, path, *args, **kwargs):
            if path.endswith("/config"):
                return {"enabled": True}
            if path.endswith("/me"):
                return {"email":"example@example.invalid", "admin":False, "profile":profile}
            if path.endswith("/draft"):
                return {"source":"Farm idea","draft":"Initial pitch"}
            if path.endswith("/shortlist") or path.endswith("/connections"):
                return []
            if path.endswith("/directory"):
                return [dict(profile,id="investor1",role="Investor",name="Demo Investor",status="approved",amount=30)]
            if path.endswith("/match"):
                return []
            return {}
        with patch("frontend.live.api", side_effect=reply):
            a = AppTest.from_file(str(P))
            a.session_state["live_workspace"] = True
            a.session_state["live_session"] = {"access_token":"test"}
            a.session_state["live_expiry"] = time.time()+3600
            a.run()
            self.assertFalse(a.exception)
            self.assertTrue(any("Awaiting review" in m.value for m in a.markdown))
            a.radio[0].set_value("Pitch Studio").run()
            self.assertFalse(a.exception)
            self.assertEqual(a.text_area(key="live_draft").value,"Initial pitch")
            next(b for b in a.button if b.label == "Create editable template").click().run()
            self.assertIn("Farm idea",a.text_area(key="live_draft").value)
            self.assertFalse(a.exception)
            a.radio[0].set_value("Discovery").run()
            self.assertFalse(a.exception)
            self.assertTrue(any("Demo Investor" in m.value for m in a.markdown))

    def test_connection_dashboard(self):
        profile = dict(id="investor1", role="Investor", name="Capital", sector="Agriculture",
                       location="Remote", stage="Seed", amount=50, description="Farm funding", status="approved")
        peer = dict(profile,id="founder1",role="Founder",name="Farm")
        row = dict(id="connection1",peer_id="founder1",peer=peer,status="pending",incoming=True,contact_email=None)
        actions = []
        def reply(base, method, path, *args, **kwargs):
            if path.endswith("/config"):
                return {"enabled":True}
            if path.endswith("/me"):
                return {"email":"investor@example.invalid","admin":False,"profile":profile}
            if path.endswith("/contact"):
                return {"email":"investor@example.invalid"}
            if path.endswith("/connections"):
                return [row]
            if path.endswith("/connection1"):
                actions.append(args[0])
                row.update(status="accepted", contact_email="founder@example.invalid")
                return {"ok":True}
            return []
        with patch("frontend.live.api", side_effect=reply):
            a = AppTest.from_file(str(P))
            a.session_state["live_workspace"] = True
            a.session_state["live_session"] = {"access_token":"test"}
            a.run()
            a.radio[0].set_value("Connections").run()
            self.assertFalse(a.exception)
            self.assertFalse(any("Shared email:" in t.value for t in a.text))
            next(b for b in a.button if b.label=="Accept").click().run()
            self.assertFalse(a.exception)
            self.assertEqual(actions,[{"status":"accepted"}])
            self.assertTrue(any("Shared email: founder@example.invalid" in t.value for t in a.text))
