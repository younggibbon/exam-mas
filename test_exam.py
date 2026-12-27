import unittest
from exam import Session, check


class Stub:
    def choose(self, report):
        assert report["action"] == "hint"
        return 1, {"choice": "B"}


class ExamTest(unittest.TestCase):
    def test_perfect(self):
        for number in range(50):
            s = Session(number)
            for task in s.tasks:
                s.submit(str(task.target))
            self.assertEqual((s.i, s.score, s.errors), (6, 12, {}))

    def test_second(self):
        s = Session(10, Stub())
        self.assertIn("10 000", s.submit("0,08"))
        self.assertEqual(s.i, 0)
        s.submit("0,5")
        self.assertEqual(s.score, 1)
        self.assertEqual(s.log[0]["before"]["errors"], {})
        self.assertEqual(s.log[1]["before"]["errors"], {"Байес": 1})
        self.assertIn("Байес | 1", s.summary())

    def test_review(self):
        s = Session(10, Stub())
        s.submit("0")
        s.submit("0")
        self.assertEqual((s.score, s.i), (0, 1))
        self.assertIn("Байес | 2", s.summary())

    def test_format(self):
        s = Session(10)
        for raw in ["nan", "inf", "abc", ""]:
            with self.assertRaises(ValueError):
                s.submit(raw)
        self.assertFalse(s.log)
        self.assertTrue(check(s.tasks[0], "0,501")[1])
        self.assertFalse(check(s.tasks[0], "0,502")[1])
        self.assertTrue(check(s.tasks[2], "в")[1])
