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
            next(w for w in a.radio if w.label == "Workspace").set_value("Discovery").run()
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

    def test_live_guided_pitch_and_ai_consent(self):
        import time
        profile = dict(id="founder1", role="Founder", name="Farm", sector="Agriculture",
                       location="Jaipur", stage="Seed", amount=25, description="Irrigation", status="approved")
        def reply(base, method, path, *args, **kwargs):
            if path.endswith("/config"): return {"enabled": True}
            if path.endswith("/me"): return {"email":"test@example.invalid","admin":False,"profile":profile}
            if path.endswith("/draft"): return {"source":"My idea","draft":"Initial"}
            if path.endswith("/pitch/generate"): return {"mode":"Gemini","pitch":"Test generated pitch"}
            return []
        with patch("frontend.live.api", side_effect=reply) as api:
            a = AppTest.from_file(str(P))
            a.session_state["live_workspace"]=True
            a.session_state["live_session"]={"access_token":"test"}
            a.session_state["live_expiry"]=time.time()+3600
            a.run()
            next(w for w in a.radio if w.label=="Workspace").set_value("Pitch Studio").run()
            self.assertTrue(next(w for w in a.button if w.label=="Generate with Gemini").disabled)
            next(w for w in a.radio if w.label=="Input method").set_value("Guided questions").run()
            a.text_area(key="live_guide_Customer").set_value("Small farms").run()
            next(w for w in a.button if w.label=="Add answer to idea").click().run()
            self.assertIn("Small farms",a.text_area(key="live_source").value)
            next(w for w in a.checkbox if "Google Gemini" in w.label).check().run()
            next(w for w in a.button if w.label=="Generate with Gemini").click().run()
            self.assertEqual(a.text_area(key="live_draft").value,"Test generated pitch")
            calls=[c for c in api.call_args_list if c.args[2]=="/account/pitch/generate"]
            self.assertEqual(len(calls),1)
            self.assertTrue(calls[0].args[3]["use_ai"])
            self.assertFalse(a.exception)

    def test_founder_share_and_withdraw(self):
        import time
        profile = dict(id="founder1",role="Founder",name="Farm",sector="Agriculture",
                       location="Jaipur",stage="Seed",amount=25,description="Farm",status="approved")
        peer = dict(profile,id="investor1",role="Investor",name="Capital")
        connection = dict(id="conn",peer_id="investor1",peer=peer,status="accepted",incoming=False)
        shares = []
        def reply(base, method, path, *args, **kwargs):
            if path.endswith("/config"): return {"enabled":True}
            if path.endswith("/me"): return {"email":"test@example.invalid","admin":False,"profile":profile}
            if path.endswith("/contact"): return {"email":"test@example.invalid"}
            if path.endswith("/connections"): return [connection]
            if path.endswith("/pitch-shares"): return shares
            if path.endswith("/pitch-shares/conn"):
                if method=="POST": shares.append({"connection_id":"conn","brief":args[0]["brief"]})
                if method=="DELETE": shares.clear()
                return {"ok":True}
            return []
        with patch("frontend.live.api", side_effect=reply):
            a = AppTest.from_file(str(P))
            a.session_state["live_workspace"]=True
            a.session_state["live_session"]={"access_token":"test"}
            a.session_state["live_expiry"]=time.time()+3600
            a.run()
            next(w for w in a.radio if w.label=="Workspace").set_value("Connections").run()
            a.text_area(key="brief_conn").set_value("Redacted brief").run()
            next(w for w in a.button if w.label=="Share this pitch").click().run()
            self.assertEqual(a.text_area(key="shared_conn").value,"Redacted brief")
            next(w for w in a.button if w.label=="Withdraw shared pitch").click().run()
            self.assertEqual(shares,[])
            self.assertFalse(a.exception)
