import os
import unittest

from helpers import (
    STANDING_TEXT,
    bounded_tree,
    git_folder_of,
    make_work_tree,
    run_program,
    scratch,
)


class Marker(unittest.TestCase):
    def test_set_writes_the_text_in_the_work_trees_git_folder_and_nothing_in_the_tree(self):
        home, main, side = bounded_tree(self)
        marker = main / ".git" / "worktrees" / "side" / "pod-bounds.md"
        self.assertEqual(marker.read_text(), STANDING_TEXT)
        self.assertEqual(sorted(os.listdir(side)), [".git"])

    def test_set_prints_where_the_marker_is(self):
        home = scratch(self)
        main, side = make_work_tree(home)
        text = home / "standing.md"
        text.write_text(STANDING_TEXT)
        result = run_program(home, ["set", "--worktree", str(side), "--text-file", str(text)])
        marker = main / ".git" / "worktrees" / "side" / "pod-bounds.md"
        self.assertEqual(result.stdout.strip(), str(marker))

    def test_a_second_set_replaces_the_text(self):
        home, main, side = bounded_tree(self)
        text = home / "later.md"
        text.write_text("Later words.\n")
        result = run_program(home, ["set", "--worktree", str(side), "--text-file", str(text)])
        self.assertEqual(result.returncode, 0)
        marker = main / ".git" / "worktrees" / "side" / "pod-bounds.md"
        self.assertEqual(marker.read_text(), "Later words.\n")

    def test_set_refuses_a_folder_that_is_no_work_tree(self):
        home = scratch(self)
        plain = home / "plain"
        plain.mkdir()
        text = home / "standing.md"
        text.write_text(STANDING_TEXT)
        result = run_program(home, ["set", "--worktree", str(plain), "--text-file", str(text)])
        self.assertEqual(result.returncode, 1)
        self.assertIn("no git work tree", result.stderr)

    def test_set_refuses_a_main_checkout(self):
        home = scratch(self)
        main, _ = make_work_tree(home)
        text = home / "standing.md"
        text.write_text(STANDING_TEXT)
        result = run_program(home, ["set", "--worktree", str(main), "--text-file", str(text)])
        self.assertEqual(result.returncode, 1)
        self.assertIn("main checkout", result.stderr)
        self.assertFalse((main / ".git" / "pod-bounds.md").exists())

    def test_set_refuses_a_text_with_no_words(self):
        home = scratch(self)
        main, side = make_work_tree(home)
        text = home / "standing.md"
        text.write_text("  \n")
        result = run_program(home, ["set", "--worktree", str(side), "--text-file", str(text)])
        self.assertEqual(result.returncode, 1)
        self.assertFalse((main / ".git" / "worktrees" / "side" / "pod-bounds.md").exists())

    def test_set_refuses_where_the_plugin_is_not_on_in_the_session(self):
        home = scratch(self)
        main, side = make_work_tree(home)
        text = home / "standing.md"
        text.write_text(STANDING_TEXT)
        another = home / "another plugin" / "bin"
        another.mkdir(parents=True)
        path = os.pathsep.join([os.environ["PATH"], "", str(another)])
        result = run_program(home, ["set", "--worktree", str(side), "--text-file", str(text)], extra={"PATH": path})
        self.assertEqual(result.returncode, 1)
        self.assertIn("the pod plugin is not on in this session", result.stderr)
        self.assertEqual([name for name in os.listdir(main / ".git" / "worktrees" / "side") if name.startswith("pod-")], [])

    def test_show_says_whether_a_tree_is_bounded(self):
        home, main, side = bounded_tree(self)
        bounded = run_program(home, ["show", "--worktree", str(side)])
        self.assertEqual(bounded.returncode, 0)
        self.assertTrue(bounded.stdout.startswith("bounded "))
        plain = run_program(home, ["show", "--worktree", str(main)])
        self.assertEqual(plain.returncode, 1)
        self.assertEqual(plain.stdout.strip(), "not bounded")

    def test_clear_removes_the_marker_and_is_quiet_where_there_is_none(self):
        home, main, side = bounded_tree(self)
        first = run_program(home, ["clear", "--worktree", str(side)])
        second = run_program(home, ["clear", "--worktree", str(side)])
        self.assertEqual((first.returncode, second.returncode), (0, 0))
        self.assertFalse((main / ".git" / "worktrees" / "side" / "pod-bounds.md").exists())

    def test_set_keeps_the_words_of_a_text_and_ends_each_line_as_a_mac_does(self):
        home = scratch(self)
        main, side = make_work_tree(home)
        text = home / "standing.md"
        text.write_bytes(b"one\r\ntwo\rthree \xc3\xa9\n")
        self.assertEqual(run_program(home, ["set", "--worktree", str(side), "--text-file", str(text)]).returncode, 0)
        self.assertEqual((git_folder_of(main) / "pod-bounds.md").read_bytes(), b"one\ntwo\nthree \xc3\xa9\n")

    def test_set_sets_nothing_where_the_text_cannot_be_read_or_holds_only_white_space(self):
        home = scratch(self)
        main, side = make_work_tree(home)
        text = home / "standing.md"
        white_space = b"\x1c\x1d\x1e\x1f \t\x0b\x0c\xc2\x85\xc2\xa0\xe3\x80\x80"
        cases = {"missing": None, "a folder": "folder", "not text": b"\xff\xfe", "white space": white_space}
        for name, held in cases.items():
            with self.subTest(case=name):
                if held == "folder":
                    text.mkdir()
                elif held is not None:
                    text.write_bytes(held)
                result = run_program(home, ["set", "--worktree", str(side), "--text-file", str(text)])
                self.assertEqual((result.returncode, result.stdout), (1, ""))
                self.assertEqual([left for left in os.listdir(git_folder_of(main)) if left.startswith("pod-")], [])
                if held == "folder":
                    text.rmdir()

    def test_a_reason_is_given_where_the_text_cannot_be_read_or_holds_no_words(self):
        home = scratch(self)
        _, side = make_work_tree(home)
        empty = home / "empty.md"
        empty.write_text("\n")
        for text, words in ((home / "missing.md", "the text could not be read"), (empty, "holds no words, so nothing was set")):
            result = run_program(home, ["set", "--worktree", str(side), "--text-file", str(text)])
            self.assertIn(words, result.stderr)

    def test_a_flag_may_be_joined_to_its_value_shortened_or_given_twice(self):
        home, _, side = bounded_tree(self)
        for words in (["--worktree=" + str(side)], ["--work", str(side)], ["--w=" + str(side)], ["--worktree", "/", "--worktree", str(side)]):
            with self.subTest(words=words):
                self.assertEqual(run_program(home, ["show", *words]).returncode, 0)

    def test_an_empty_folder_means_the_folder_the_program_is_started_in(self):
        home, _, side = bounded_tree(self)
        self.assertEqual(run_program(home, ["show", "--worktree", ""], cwd=side).returncode, 0)
        self.assertEqual(run_program(home, ["show", "--worktree", ""]).returncode, 1)

    def test_a_wrong_use_exits_2_and_says_how_the_program_is_used(self):
        home, _, side = bounded_tree(self)
        wrong = (
            ["bind", "--worktree", str(home)],
            ["--worktree", str(side), "show"],
            ["set"],
            ["set", "--worktree", str(side)],
            ["set", "--text-file", str(home / "standing.md")],
            ["show"],
            ["show", "--worktree"],
            ["show", "--worktree", "--worktree"],
            ["show", "--worktree", str(side), "more"],
            ["show", "--worktree", str(side), "--text-file", "x"],
            ["clear", "--all", "--worktree", str(side)],
        )
        for words in wrong:
            with self.subTest(words=words):
                result = run_program(home, words)
                self.assertEqual((result.returncode, result.stdout), (2, ""))
                self.assertIn("usage: pod-bounds", result.stderr)
        self.assertEqual(run_program(home, ["show", "--worktree", str(side)]).returncode, 0)

    def test_help_is_printed_for_the_program_and_for_each_command(self):
        home = scratch(self)
        for words in (["--help"], ["-h"], ["set", "--help"], ["show", "-h"], ["clear", "--help"]):
            with self.subTest(words=words):
                result = run_program(home, words)
                self.assertEqual((result.returncode, result.stderr), (0, ""))
                self.assertIn("usage: pod-bounds", result.stdout)


if __name__ == "__main__":
    unittest.main()
