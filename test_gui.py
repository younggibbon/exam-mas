import unittest

from gui import InvalidInput, Practice


class TestTutor:
    def choose(self, report):
        return 0, dict(model="test", probabilities=[0.6, 0.4], choice="A", prompt="target")


class PracticeTest(unittest.TestCase):
    def setUp(self):
        self.app = Practice()
        self.app.session.tutor = TestTutor()

    def test_demo_runs_exam(self):
        self.app.reset(10, demo=True)
        for _ in range(7):
            self.app.submit(None)
        self.assertEqual(self.app.state()["points"], 11)
        self.assertEqual(self.app.state()["errors"], {"Байес": 1})
        self.assertEqual(self.app.export()["turns"][0]["llm"]["choice"], "A")
        with self.assertRaises(InvalidInput):
            self.app.submit(None)

    def test_no_answer_leaks(self):
        self.app.submit("0.08")
        data = self.app.state()
        self.assertNotIn("target", data["tasks"][0])
        self.assertNotIn("target", data["turns"][0]["report"])
        self.assertNotIn("prompt", data["turns"][0]["llm"])
        with self.assertRaises(InvalidInput):
            self.app.export()

    def test_reset(self):
        self.app.submit("0")
        self.app.reset(17)
        data = self.app.state()
        self.assertIn("27%", data["tasks"][0]["question"])
        self.assertEqual(data["errors"], {})
        self.assertFalse(data["demo"])
        self.assertEqual(data["turns"], [])

    def test_input(self):
        for number in [0, -1, 10000, "1", True, None]:
            with self.assertRaises(InvalidInput):
                self.app.reset(number)
        for raw in [None, "нет", "NaN", "1" * 41]:
            with self.assertRaises(InvalidInput):
                self.app.submit(raw)
        self.assertEqual(self.app.revision, 0)
