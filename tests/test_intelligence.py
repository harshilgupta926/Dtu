import unittest
from unittest.mock import patch
from backend.main import PROFILES
from backend.intelligence import generate_pitch, rank_investors

class IntelligenceTests(unittest.TestCase):
    def test_local_template(self):
        with patch.dict("os.environ", {"GEMINI_API_KEY": ""}):
            result = generate_pitch("Farm irrigation")
        self.assertEqual(result["mode"], "local template")
        self.assertIn("Farm irrigation", result["pitch"])

    def test_matching(self):
        results = rank_investors(PROFILES, "sustainable rural agriculture", "Agriculture", "Seed", 25)
        self.assertEqual(results[0]["profile"]["name"], "Demo Impact Ventures")
        self.assertTrue(all(0 <= r["score"] <= 100 for r in results))
        self.assertTrue(all(r["profile"]["role"] == "Investor" for r in results))
