import unittest

from helpers import REPO

REFERENCES = REPO / "skills" / "pod" / "references"
BLANKS = {
    "bounds.md": ["<name>", "<date>", "<run note>", "<skill folder>"],
    "step-task.md": [
        "<step>",
        "<name>",
        "<arguments>",
        "<date>",
        "<marker>",
        "<skill folder>",
        "<instruction files>",
        "<plugin folder>",
        "<command>",
        "<checkout>",
        "<the owner's words>",
        "<settled so far>",
        "<the last line of the step before>",
    ],
}


def given_part(name):
    return (REFERENCES / name).read_text().split("\n---\n", 1)[1]


class Texts(unittest.TestCase):
    def test_each_text_a_worker_is_given_holds_its_blanks_and_no_other(self):
        for name, blanks in BLANKS.items():
            with self.subTest(name=name):
                text = given_part(name)
                for blank in blanks:
                    self.assertIn(blank, text)
                    text = text.replace(blank, "filled")
                self.assertNotIn("<", text)

    def test_the_part_a_worker_is_given_starts_below_one_dividing_line(self):
        for name in BLANKS:
            with self.subTest(name=name):
                self.assertEqual((REFERENCES / name).read_text().count("\n---\n"), 1)


if __name__ == "__main__":
    unittest.main()
