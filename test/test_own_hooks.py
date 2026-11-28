import os
import unittest

from helpers import (
    STANDING_TEXT,
    add_hook_entries,
    bounded_tree,
    git_folder_of,
    make_work_tree,
    run_git,
    run_program,
    scratch,
)


def write_hook(folder, name, home, code=3):
    folder.mkdir(parents=True, exist_ok=True)
    seen = home / (name + ".seen")
    hook = folder / name
    hook.write_text('#!/bin/sh\nprintf \'%s\\n\' "$0" "$@" > "' + str(seen) + '"\ncat >> "' + str(seen) + '"\nexit ' + str(code) + "\n")
    hook.chmod(0o755)
    return seen


def run_hook(home, side, name, *arguments):
    given = home / "given.txt"
    given.write_text("what the hook is given\n")
    return run_git(
        home, side, "hook", "run", "--allow-unknown-hook-name", "--to-stdin=" + str(given), name, "--", *arguments
    )


class TheRepositorysOwnHooks(unittest.TestCase):
    def test_a_hook_in_the_default_folder_runs_in_a_bounded_work_tree_with_its_arguments_its_input_and_its_exit_code(self):
        home, main, side = bounded_tree(self)
        seen = write_hook(main / ".git" / "hooks", "commit-msg", home)
        result = run_hook(home, side, "commit-msg", "one", "two words")
        self.assertEqual(result.returncode, 3, result.stderr)
        name, *rest = seen.read_text().splitlines()
        self.assertEqual(os.path.realpath(name), str(main / ".git" / "hooks" / "commit-msg"))
        self.assertEqual(rest, ["one", "two words", "what the hook is given"])

    def test_a_hook_in_a_folder_the_repository_names_after_the_bounds_were_set_runs_too(self):
        home, main, side = bounded_tree(self)
        theirs = home / "their hooks"
        seen = write_hook(theirs, "pre-commit", home, code=4)
        write_hook(main / ".git" / "hooks", "pre-commit", home, code=9)
        run_git(home, main, "config", "core.hooksPath", str(theirs))
        result = run_hook(home, side, "pre-commit", "one")
        self.assertEqual(result.returncode, 4, result.stderr)
        self.assertEqual(seen.read_text().splitlines(), [str(theirs / "pre-commit"), "one", "what the hook is given"])

    def test_where_more_than_one_hooks_folder_is_named_the_one_git_reads_last_is_the_repositorys(self):
        home = scratch(self)
        main, side = make_work_tree(home)
        add_hook_entries(home)
        owners, repositorys = home / "the owner's hooks", home / "the repository's hooks"
        write_hook(owners, "pre-commit", home, code=8)
        write_hook(owners, "only-the-owners", home)
        seen = write_hook(repositorys, "pre-commit", home, code=4)
        write_hook(repositorys, "only-the-repositorys", home)
        run_git(home, main, "config", "--global", "core.hooksPath", str(owners))
        run_git(home, main, "config", "core.hooksPath", str(repositorys))
        text = home / "standing.md"
        text.write_text(STANDING_TEXT)
        result = run_program(home, ["set", "--worktree", str(side), "--text-file", str(text)])
        self.assertEqual(result.returncode, 0, result.stderr)
        names = os.listdir(git_folder_of(main) / "pod-hooks")
        self.assertIn("only-the-repositorys", names)
        self.assertNotIn("only-the-owners", names)
        ran = run_hook(home, side, "pre-commit", "one")
        self.assertEqual(ran.returncode, 4, ran.stderr)
        self.assertEqual(seen.read_text().splitlines()[0], str(repositorys / "pre-commit"))

    def test_a_hooks_folder_inside_the_working_tree_is_found_from_a_folder_inside_it(self):
        home, main, side = bounded_tree(self)
        seen = write_hook(side / ".husky" / "_", "pre-commit", home, code=5)
        run_git(home, main, "config", "core.hooksPath", ".husky/_")
        inner = side / "inner"
        inner.mkdir()
        given = home / "given.txt"
        given.write_text("what the hook is given\n")
        result = run_git(home, side, "hook", "run", "--to-stdin=" + str(given), "pre-commit", cwd=inner)
        self.assertEqual(result.returncode, 5, result.stderr)
        self.assertEqual(seen.read_text().splitlines()[1:], ["what the hook is given"])

    def test_a_name_with_no_hook_of_the_repositorys_exits_0(self):
        home, main, side = bounded_tree(self)
        result = run_hook(home, side, "post-checkout", "a", "b", "1")
        self.assertEqual((result.returncode, result.stderr), (0, ""))

    def test_a_hook_that_is_there_and_cannot_be_run_is_passed_over_as_git_passes_over_it(self):
        home, main, side = bounded_tree(self)
        seen = write_hook(main / ".git" / "hooks", "post-merge", home)
        (main / ".git" / "hooks" / "post-merge").chmod(0o644)
        result = run_hook(home, side, "post-merge", "0")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(seen.exists())

    def test_every_name_git_documents_but_the_push_hook_is_a_pass_through(self):
        home, main, side = bounded_tree(self)
        hooks = git_folder_of(main) / "pod-hooks"
        names = sorted(os.listdir(hooks))
        self.assertEqual(len(names), 28)
        for name in ("pre-commit", "commit-msg", "post-checkout", "reference-transaction", "post-index-change"):
            self.assertIn(name, names)
        texts = {(hooks / name).read_text() for name in names if name != "pre-push"}
        self.assertEqual(len(texts), 1)
        self.assertNotEqual((hooks / "pre-push").read_text(), texts.pop())
        self.assertTrue(all(os.access(hooks / name, os.X_OK) for name in names))

    def test_a_hook_under_a_name_of_the_repositorys_own_gets_a_pass_through_and_a_sample_gets_none(self):
        home = scratch(self)
        main, side = make_work_tree(home)
        add_hook_entries(home)
        own = main / ".git" / "hooks"
        seen = write_hook(own, "their-own-check", home, code=6)
        write_hook(own, "pre-commit.sample", home)
        (own / "a-folder").mkdir()
        (own / "notes.txt").write_text("not a hook\n")
        text = home / "standing.md"
        text.write_text(STANDING_TEXT)
        result = run_program(home, ["set", "--worktree", str(side), "--text-file", str(text)])
        self.assertEqual(result.returncode, 0, result.stderr)
        names = os.listdir(git_folder_of(main) / "pod-hooks")
        self.assertIn("their-own-check", names)
        for name in ("pre-commit.sample", "a-folder", "notes.txt"):
            self.assertNotIn(name, names)
        ran = run_hook(home, side, "their-own-check", "one")
        self.assertEqual(ran.returncode, 6, ran.stderr)
        self.assertEqual(seen.read_text().splitlines()[1:], ["one", "what the hook is given"])

    def test_the_repositorys_own_push_hook_does_not_run_in_a_bounded_work_tree(self):
        home, main, side = bounded_tree(self)
        seen = write_hook(main / ".git" / "hooks", "pre-push", home, code=0)
        result = run_hook(home, side, "pre-push", "origin", "somewhere")
        self.assertEqual(result.returncode, 1)
        self.assertIn("a push does not leave this machine in a pod run", result.stderr)
        self.assertFalse(seen.exists())


if __name__ == "__main__":
    unittest.main()
