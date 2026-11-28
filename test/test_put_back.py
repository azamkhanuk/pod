import json
import os
import shutil
import subprocess
import unittest

from helpers import (
    PROGRAM,
    PYTHON,
    STANDING_TEXT,
    blob,
    bounded_tree,
    decision,
    environment,
    git_folder_of,
    make_remote,
    make_work_tree,
    remote_refs,
    run_git,
    run_program,
    scratch,
    shell_call,
)


def push_is_refused(test, home, main, side, remote):
    new = blob(home, side, "new\n")
    result = run_git(home, side, "push", "origin", new + ":refs/tags/new")
    test.assertEqual(result.returncode, 1, result.stderr)
    test.assertIn("a push does not leave this machine in a pod run", result.stderr)
    test.assertEqual(remote_refs(home, remote), [])


class ThePushHookIsPutBack(unittest.TestCase):
    def test_a_push_hook_that_was_replaced_is_the_runs_own_again_after_one_tool_call(self):
        home, main, side = bounded_tree(self)
        remote = make_remote(home, main)
        push_hook = git_folder_of(main) / "pod-hooks" / "pre-push"
        own = push_hook.read_text()
        push_hook.write_text("#!/bin/sh\nexit 0\n")
        result = run_program(home, stdin=shell_call(side, "ls"))
        self.assertEqual((result.returncode, decision(result)), (0, None))
        self.assertEqual(push_hook.read_text(), own)
        push_is_refused(self, home, main, side, remote)

    def test_a_push_hook_that_was_removed_or_can_no_longer_be_run_is_put_back(self):
        home, main, side = bounded_tree(self)
        remote = make_remote(home, main)
        push_hook = git_folder_of(main) / "pod-hooks" / "pre-push"
        push_hook.chmod(0o644)
        run_program(home, stdin=shell_call(side, "ls"))
        self.assertTrue(os.access(push_hook, os.X_OK))
        push_hook.unlink()
        run_program(home, stdin=shell_call(side, "ls"))
        push_is_refused(self, home, main, side, remote)

    def test_a_hooks_folder_that_was_removed_is_written_again_with_its_pass_throughs(self):
        home, main, side = bounded_tree(self)
        remote = make_remote(home, main)
        hooks = git_folder_of(main) / "pod-hooks"
        names = sorted(os.listdir(hooks))
        shutil.rmtree(hooks)
        run_program(home, stdin=shell_call(side, "ls"))
        self.assertEqual(sorted(os.listdir(hooks)), names)
        push_is_refused(self, home, main, side, remote)

    def test_a_hook_that_something_else_put_in_the_runs_folder_is_left_when_the_push_hook_is_put_back(self):
        home, main, side = bounded_tree(self)
        hooks = git_folder_of(main) / "pod-hooks"
        (hooks / "pre-commit").write_text("#!/bin/sh\nexit 7\n")
        (hooks / "pre-push").write_text("#!/bin/sh\nexit 0\n")
        run_program(home, stdin=shell_call(side, "ls"))
        self.assertEqual((hooks / "pre-commit").read_text(), "#!/bin/sh\nexit 7\n")
        self.assertIn("pod run", (hooks / "pre-push").read_text())

    def test_the_push_hook_is_put_back_for_input_the_hook_cannot_read(self):
        home, main, side = bounded_tree(self)
        push_hook = git_folder_of(main) / "pod-hooks" / "pre-push"
        own = push_hook.read_text()
        push_hook.write_text("#!/bin/sh\nexit 0\n")
        result = run_program(home, stdin="{ not json", cwd=side)
        self.assertEqual(decision(result), "deny")
        self.assertEqual(push_hook.read_text(), own)

    def test_a_call_is_denied_where_the_push_hook_cannot_be_put_back(self):
        home, main, side = bounded_tree(self)
        hooks = git_folder_of(main) / "pod-hooks"
        (hooks / "pre-push").unlink()
        (hooks / "pre-push").mkdir()
        (hooks / "pre-push" / "in-the-way").write_text("x\n")
        result = run_program(home, stdin=shell_call(side, "ls"))
        self.assertEqual((result.returncode, decision(result)), (0, "deny"))
        reason = json.loads(result.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("the push hook could not be put back", reason)
        self.assertEqual(sorted(name for name in os.listdir(hooks) if name.startswith(".")), [])

    def test_tool_calls_that_arrive_together_after_the_push_hook_was_replaced_all_pass(self):
        home, main, side = bounded_tree(self)
        push_hook = git_folder_of(main) / "pod-hooks" / "pre-push"
        own = push_hook.read_text()
        call = shell_call(side, "ls").encode()
        for _ in range(12):
            push_hook.write_text("#!/bin/sh\nexit 0\n")
            together = [
                subprocess.Popen(
                    [PYTHON, "-I", str(PROGRAM)],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    cwd=str(home),
                    env=environment(home),
                )
                for _ in range(6)
            ]
            for process in together:
                process.stdin.write(call)
                process.stdin.close()
            answers = [(process.stdout.read(), process.stderr.read(), process.wait()) for process in together]
            for process in together:
                process.stdout.close()
                process.stderr.close()
            self.assertEqual(answers, [(b"", b"", 0)] * 6)
            self.assertEqual(push_hook.read_text(), own)

    def test_a_work_tree_bounded_by_a_marker_alone_gets_no_hooks_folder_from_a_tool_call(self):
        home = scratch(self)
        main, side = make_work_tree(home)
        (git_folder_of(main) / "pod-bounds.md").write_text(STANDING_TEXT)
        result = run_program(home, stdin=shell_call(side, "git -C . push"))
        self.assertEqual(decision(result), "deny")
        self.assertEqual(sorted(name for name in os.listdir(git_folder_of(main)) if name.startswith("pod-")), ["pod-bounds.md"])

    def test_a_session_that_is_not_bounded_writes_nothing(self):
        home, main, side = bounded_tree(self)
        run_program(home, ["clear", "--worktree", str(side)])
        before = sorted(os.listdir(git_folder_of(main)))
        result = run_program(home, stdin=shell_call(side, "ls"))
        self.assertEqual(decision(result), None)
        self.assertEqual(sorted(os.listdir(git_folder_of(main))), before)


if __name__ == "__main__":
    unittest.main()
