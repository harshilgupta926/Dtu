import unittest
from backend.main import health, profiles

class DemoTests(unittest.TestCase):
    def test_health(self):
        self.assertEqual(health()["mode"], "demo")
    def test_profiles(self):
        self.assertEqual({p["role"] for p in profiles()}, {"Founder", "Investor"})
        self.assertTrue(all(p["amount"] > 0 for p in profiles()))

if __name__ == "__main__":
    unittest.main()
