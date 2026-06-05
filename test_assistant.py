import unittest

from assistant import build_reply, suggest_revision


class AssistantTests(unittest.TestCase):
    def test_suggest_revision_basic_fixes(self) -> None:
        self.assertEqual(suggest_revision("i am agree"), "I agree.")

    def test_build_reply_contains_sections(self) -> None:
        reply = build_reply("i like english", 1)
        self.assertIn("Coach:", reply)
        self.assertIn("Suggested revision:", reply)
        self.assertIn("Next question:", reply)


if __name__ == "__main__":
    unittest.main()
