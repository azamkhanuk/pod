import os
import unittest

from helpers import (
    STANDING_TEXT,
    bounded_tree,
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

    def test_a_command_the_program_does_not_know_is_a_usage_error(self):
        home = scratch(self)
        result = run_program(home, ["bind", "--worktree", str(home)])
        self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
