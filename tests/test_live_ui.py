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
