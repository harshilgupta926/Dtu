import unittest
from unittest.mock import Mock, patch
from backend.main import PROFILES
from backend.intelligence import follow_up_questions, generate_pitch, local_pitch_template, rank_investors

class IntelligenceTests(unittest.TestCase):
    def test_local_template(self):
        with patch.dict("os.environ", {"GEMINI_API_KEY": ""}):
            result = generate_pitch("Farm irrigation")
        self.assertEqual(result["mode"], "local template")
        self.assertIn("Farm irrigation", result["pitch"])
        self.assertEqual(result["follow_up_questions"], follow_up_questions("Farm irrigation"))

    def test_local_pitch_template_keeps_follow_up_questions(self):
        result = local_pitch_template("We sell to farmers.")
        self.assertIn("What specific problem", result["follow_up_questions"][0])
        self.assertTrue(
            any("funding" in question.casefold() for question in result["follow_up_questions"])
        )

    def test_gemini_pitch_keeps_follow_up_questions(self):
        response = Mock()
        response.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": "Structured pitch"}]}}]
        }
        with (
            patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}),
            patch("backend.intelligence.requests.post", return_value=response) as post,
        ):
            result = generate_pitch("Farm irrigation")
        self.assertEqual(result["mode"], "Gemini")
        self.assertEqual(result["pitch"], "Structured pitch")
        self.assertEqual(result["follow_up_questions"], follow_up_questions("Farm irrigation"))
        post.assert_called_once()

    def test_matching(self):
        results = rank_investors(PROFILES, "sustainable rural agriculture", "Agriculture", "Seed", 25)
        self.assertEqual(results[0]["profile"]["name"], "Demo Impact Ventures")
        self.assertTrue(all(0 <= r["score"] <= 100 for r in results))
        self.assertTrue(all(r["profile"]["role"] == "Investor" for r in results))
