import json
import os
import re
import shutil
import subprocess
import unittest

from helpers import (
    PROGRAM,
    REPO,
    STANDING_TEXT,
    bounded_tree,
    decision,
    environment,
    make_work_tree,
    scratch,
    session_start,
    shell_call,
)

SHIPPED = (".claude-plugin", "hooks", "skills")


def installed_copy(home):
    root = home / "plugin cache" / "pod" / "0.2.0"
    for folder in SHIPPED:
        shutil.copytree(REPO / folder, root / folder)
    (root / "bin").mkdir()
    shutil.copy2(PROGRAM, root / "bin" / "pod-bounds")
    return root


def hooks_of(root, event):
    return json.loads((root / "hooks" / "hooks.json").read_text())["hooks"][event]


def run_hook(home, root, event, call):
    entry, = hooks_of(root, event)
    hook, = entry["hooks"]
    words = [word.replace("${CLAUDE_PLUGIN_ROOT}", str(root)) for word in [hook["command"], *hook["args"]]]
    return subprocess.run(words, input=call, capture_output=True, text=True, cwd=str(home), env=environment(home))


def run_command(home, root, *words):
    env = environment(home, {"PATH": os.environ["PATH"] + os.pathsep + str(root / "bin")})
    return subprocess.run(["/bin/sh", "-c", 'pod-bounds "$@"', "sh", *words], capture_output=True, text=True, cwd=str(home), env=env)


class ThePlugin(unittest.TestCase):
    def test_the_manifest_names_the_plugin_its_version_and_the_plugin_it_needs(self):
        manifest = json.loads((REPO / ".claude-plugin" / "plugin.json").read_text())
        self.assertEqual(manifest["name"], "pod")
        self.assertRegex(manifest["version"], r"^\d+\.\d+\.\d+$")
        self.assertEqual(manifest["dependencies"], ["context-central"])

    def test_the_hooks_run_before_each_tool_the_bounds_are_about_and_at_each_start_of_a_session(self):
        before, = hooks_of(REPO, "PreToolUse")
        start, = hooks_of(REPO, "SessionStart")
        for tool in ("Bash", "Monitor", "REPL", "mcp__tracker__create_issue"):
            self.assertTrue(re.fullmatch(before["matcher"], tool), tool)
        self.assertEqual(start["matcher"].split("|"), ["startup", "resume", "clear", "compact"])

    def test_the_hooks_start_the_built_program_with_no_shell(self):
        for event in ("PreToolUse", "SessionStart"):
            entry, = hooks_of(REPO, event)
            hook, = entry["hooks"]
            self.assertEqual((hook["type"], hook["command"], hook["args"]), ("command", "${CLAUDE_PLUGIN_ROOT}/bin/pod-bounds", []))

    def test_a_hook_that_fails_blocks_the_call_and_never_the_start_of_a_session(self):
        before, start = (hooks_of(REPO, event)[0]["hooks"][0] for event in ("PreToolUse", "SessionStart"))
        self.assertEqual((before.get("onFailure"), before.get("timeout")), ("block", 10))
        self.assertEqual(set(start), {"type", "command", "args"})

    def test_an_installed_copy_refuses_a_push_in_a_bounded_work_tree_and_passes_a_read(self):
        home, _, side = bounded_tree(self)
        root = installed_copy(home)
        self.assertEqual(decision(run_hook(home, root, "PreToolUse", shell_call(side, "git -C . push"))), "deny")
        self.assertEqual(decision(run_hook(home, root, "PreToolUse", shell_call(side, "git status"))), None)

    def test_an_installed_copy_gives_a_session_the_bounds_at_its_start(self):
        home, _, side = bounded_tree(self)
        answer = run_hook(home, installed_copy(home), "SessionStart", session_start(side))
        self.assertEqual(json.loads(answer.stdout)["hookSpecificOutput"]["additionalContext"], STANDING_TEXT)

    def test_the_command_of_an_installed_copy_sets_shows_and_clears_a_work_tree(self):
        home = scratch(self)
        _, side = make_work_tree(home)
        root = installed_copy(home)
        text = home / "standing.md"
        text.write_text(STANDING_TEXT)
        done = run_command(home, root, "set", "--worktree", str(side), "--text-file", str(text))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(run_command(home, root, "show", "--worktree", str(side)).stdout.startswith("bounded "))
        self.assertEqual(run_command(home, root, "clear", "--worktree", str(side)).returncode, 0)
        self.assertEqual(run_command(home, root, "show", "--worktree", str(side)).stdout.strip(), "not bounded")

    def test_the_built_program_is_kept_out_of_the_source(self):
        listed = subprocess.run(["git", "-C", str(REPO), "ls-files", "bin"], capture_output=True, text=True).stdout
        self.assertEqual(listed, "")
        ignored = subprocess.run(["git", "-C", str(REPO), "check-ignore", "bin/pod-bounds"], capture_output=True, text=True).stdout
        self.assertEqual(ignored.strip(), "bin/pod-bounds")


if __name__ == "__main__":
    unittest.main()
