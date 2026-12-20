"""Self-checks for the developer tools, independent of the application test suite."""
import unittest
from benchmark107 import edits, norm


class ErrorMetric(unittest.TestCase):
    def test_ignore_formatting(self):
        self.assertEqual(norm(" 映画、学校。"),"映画学校")
        self.assertEqual(edits("映画、学校。","映画 学校")["edits"],0)

    def test_empty(self):
        self.assertEqual(edits("","")["chars"],0)
        self.assertEqual(edits("","字幕")["ins"],2)

    def test_invented_trailing_phrase(self):
        added = "ご視聴ありがとうございました"
        s=edits("学校","学校"+added)
        self.assertEqual(s["ins"],len(added))
        self.assertGreater(s["edits"],s["chars"])

    def test_substitution_and_deletion(self):
        s=edits("映画を見た","笑顔を見")
        self.assertEqual((s["sub"],s["delete"],s["ins"]),(2,1,0))


if __name__=='__main__':
    unittest.main()
