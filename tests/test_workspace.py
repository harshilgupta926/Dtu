import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from streamlit.testing.v1 import AppTest
from backend.main import PROFILES
from backend.intelligence import rank_investors


def reply(url, json, **kwargs):
    result = Mock()
    if url.endswith("/match"):
        result.json.return_value = rank_investors(PROFILES, **json)
    else:
        result.json.return_value = {"pitch": json["text"], "mode": "local template"}
    return result


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("requests.get")).return_value.json.return_value = PROFILES
        self.enterContext(patch("requests.post", side_effect=reply))
        self.app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "frontend/app.py")).run()

    def click(self, label):
        next(b for b in self.app.button if b.label == label).click().run()
        self.assertFalse(self.app.exception)

    def test_funding_and_draft(self):
        a = self.app
        self.assertTrue(any("90</strong>" in m.value for m in a.markdown))
        a.number_input[0].set_value(50).run()
        self.assertTrue(any("65</strong>" in m.value for m in a.markdown))
        self.click("Use sample in Pitch Studio")
        self.click("Generate structured pitch")
        self.assertEqual(a.number_input(key="ask_input").value, 50)
        self.click("Find investor matches")
        self.assertTrue(a.session_state["matches"])
        a.text_area(key="source_text").set_value("New idea").run()
        self.assertNotIn("matches", a.session_state)
        self.assertTrue(next(b for b in a.button if b.label == "Find investor matches").disabled)

    def test_shortlist(self):
        a = self.app
        a.button(key="nav_Discovery").click().run()
        self.click("Save to shortlist")
        a.checkbox[0].check().run()
        self.assertEqual(len(a.session_state["saved_Founder"]), 1)
        self.click("Remove from shortlist")
        self.assertFalse(a.session_state["saved_Founder"])


    def test_handshake_demo(self):
        a = self.app
        a.button(key="nav_Handshake Demo").click().run()
        self.click("Send simulated request")
        self.assertFalse(any("Accept simulated request" == b.label for b in a.button))
        next(w for w in a.selectbox if w.label=="Demo role").set_value("Investor").run()
        self.click("Accept simulated request")
        self.assertTrue(any("demo-founder@example.invalid" in t.value for t in a.text))
        self.click("Revoke simulated connection")
        self.assertFalse(any("demo-founder@example.invalid" in t.value for t in a.text))
