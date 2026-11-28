import json
import os
import threading
import time
import unittest
from datetime import date

from helpers import (
    HOOK_COMMAND,
    STANDING_TEXT,
    add_hook_entries,
    bounded_tree,
    make_work_tree,
    run_program,
    scratch,
    settings_file,
)


def entries(settings, event):
    return [
        entry
        for entry in json.loads(settings.read_text())["hooks"][event]
        if any("pod-bounds.py" in hook["command"] for hook in entry["hooks"])
    ]


class Marker(unittest.TestCase):
    def test_set_writes_the_text_in_the_work_trees_git_folder_and_nothing_in_the_tree(self):
        home, main, side = bounded_tree(self)
        marker = main / ".git" / "worktrees" / "side" / "pod-bounds.md"
        self.assertEqual(marker.read_text(), STANDING_TEXT)
        self.assertEqual(sorted(os.listdir(side)), [".git"])

    def test_set_prints_where_the_marker_is(self):
        home = scratch(self)
        main, side = make_work_tree(home)
        add_hook_entries(home)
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
        add_hook_entries(home)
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
        add_hook_entries(home)
        text = home / "standing.md"
        text.write_text(STANDING_TEXT)
        result = run_program(home, ["set", "--worktree", str(main), "--text-file", str(text)])
        self.assertEqual(result.returncode, 1)
        self.assertIn("main checkout", result.stderr)
        self.assertFalse((main / ".git" / "pod-bounds.md").exists())

    def test_set_refuses_a_text_with_no_words(self):
        home = scratch(self)
        main, side = make_work_tree(home)
        add_hook_entries(home)
        text = home / "standing.md"
        text.write_text("  \n")
        result = run_program(home, ["set", "--worktree", str(side), "--text-file", str(text)])
        self.assertEqual(result.returncode, 1)
        self.assertFalse((main / ".git" / "worktrees" / "side" / "pod-bounds.md").exists())

    def test_set_refuses_where_the_user_settings_lack_the_hook_entries(self):
        home = scratch(self)
        main, side = make_work_tree(home)
        text = home / "standing.md"
        text.write_text(STANDING_TEXT)
        result = run_program(home, ["set", "--worktree", str(side), "--text-file", str(text)])
        self.assertEqual(result.returncode, 1)
        self.assertIn("install.sh", result.stderr)
        self.assertFalse((main / ".git" / "worktrees" / "side" / "pod-bounds.md").exists())

    def test_set_refuses_where_the_settings_folder_in_force_lacks_the_hook_entries(self):
        home = scratch(self)
        main, side = make_work_tree(home)
        add_hook_entries(home)
        other = home / "other-profile"
        other.mkdir()
        text = home / "standing.md"
        text.write_text(STANDING_TEXT)
        result = run_program(
            home,
            ["set", "--worktree", str(side), "--text-file", str(text)],
            extra={"CLAUDE_CONFIG_DIR": str(other)},
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn(str(other), result.stderr)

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


class HookEntries(unittest.TestCase):
    def test_add_makes_a_settings_file_that_holds_both_entries(self):
        home = scratch(self)
        add_hook_entries(home)
        settings = settings_file(home)
        before, start = entries(settings, "PreToolUse"), entries(settings, "SessionStart")
        self.assertEqual(before, [{"matcher": "Bash|Monitor|REPL|mcp__.*", "hooks": [{"type": "command", "command": HOOK_COMMAND}]}])
        self.assertEqual(start, [{"matcher": "startup|resume|clear|compact", "hooks": [{"type": "command", "command": HOOK_COMMAND}]}])

    def test_add_keeps_every_other_key_and_copies_the_file_once_before_it_changes_it(self):
        home = scratch(self)
        settings = settings_file(home)
        settings.parent.mkdir(parents=True)
        original = {
            "model": "sonnet",
            "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "guard"}]}]},
        }
        settings.write_text(json.dumps(original, indent=2) + "\n")
        old_bytes = settings.read_bytes()
        add_hook_entries(home)
        now = json.loads(settings.read_text())
        self.assertEqual(now["model"], "sonnet")
        self.assertEqual(now["hooks"]["PreToolUse"][0], original["hooks"]["PreToolUse"][0])
        copies = [name for name in os.listdir(settings.parent) if name.startswith("settings.json.bak-")]
        self.assertEqual(len(copies), 1)
        self.assertEqual((settings.parent / copies[0]).read_bytes(), old_bytes)

    def test_add_keeps_its_own_copy_beside_a_copy_someone_else_made_that_day(self):
        home = scratch(self)
        settings = settings_file(home)
        settings.parent.mkdir(parents=True)
        settings.write_text('{"model": "sonnet"}\n')
        theirs = settings.parent / ("settings.json.bak-" + date.today().isoformat())
        theirs.write_text("an older copy\n")
        add_hook_entries(home)
        self.assertEqual(theirs.read_text(), "an older copy\n")
        ours = settings.parent / (theirs.name + "-pod")
        self.assertEqual(ours.read_text(), '{"model": "sonnet"}\n')

    def test_a_second_change_on_one_day_keeps_the_first_copy(self):
        home = scratch(self)
        settings = settings_file(home)
        settings.parent.mkdir(parents=True)
        settings.write_text('{"model": "sonnet"}\n')
        add_hook_entries(home)
        settings.write_text('{"model": "opus"}\n')
        add_hook_entries(home)
        copies = [name for name in os.listdir(settings.parent) if name.startswith("settings.json.bak-")]
        self.assertEqual(len(copies), 1)
        self.assertEqual((settings.parent / copies[0]).read_text(), '{"model": "sonnet"}\n')

    def test_add_writes_through_a_settings_file_that_is_a_link_and_leaves_the_link(self):
        home = scratch(self)
        kept = home / "dotfiles" / "settings.json"
        kept.parent.mkdir()
        kept.write_text('{"model": "sonnet"}\n')
        settings = settings_file(home)
        settings.parent.mkdir(parents=True)
        os.symlink(kept, settings)
        add_hook_entries(home)
        self.assertTrue(settings.is_symlink())
        self.assertEqual(len(entries(kept, "PreToolUse")), 1)
        self.assertEqual(json.loads(kept.read_text())["model"], "sonnet")

    def test_add_takes_a_settings_file_named_with_no_folder(self):
        home = scratch(self)
        result = run_program(home, ["hook-entry", "add", "--settings", "settings.json"], cwd=home)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(entries(home / "settings.json", "SessionStart")), 1)

    def test_add_leaves_a_file_that_another_program_changed_while_it_was_being_read(self):
        home = scratch(self)
        settings = settings_file(home)
        settings.parent.mkdir(parents=True)
        settings.write_text(json.dumps({"filler": ["x" * 40] * 400000}))
        theirs = '{"model": "written meanwhile"}\n'

        def write_once_the_program_has_read_the_file():
            waited_until = time.monotonic() + 30
            while not list(settings.parent.glob("settings.json.bak-*")) and time.monotonic() < waited_until:
                time.sleep(0.001)
            settings.write_text(theirs)

        writer = threading.Thread(target=write_once_the_program_has_read_the_file)
        writer.start()
        result = run_program(home, ["hook-entry", "add", "--settings", str(settings)])
        writer.join()
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("changed while it was being read", result.stderr)
        self.assertEqual(settings.read_text(), theirs)

    def test_a_second_add_changes_nothing(self):
        home = scratch(self)
        add_hook_entries(home)
        settings = settings_file(home)
        first = settings.read_bytes()
        listing = sorted(os.listdir(settings.parent))
        result = run_program(home, ["hook-entry", "add", "--settings", str(settings)])
        self.assertEqual(result.returncode, 0)
        self.assertTrue(result.stdout.startswith("ok "))
        self.assertEqual(settings.read_bytes(), first)
        self.assertEqual(sorted(os.listdir(settings.parent)), listing)

    def test_add_brings_an_entry_of_an_older_form_up_to_date_and_makes_no_second_one(self):
        home = scratch(self)
        settings = settings_file(home)
        settings.parent.mkdir(parents=True)
        older = {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": HOOK_COMMAND}]}]}}
        settings.write_text(json.dumps(older))
        add_hook_entries(home)
        found = entries(settings, "PreToolUse")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["matcher"], "Bash|Monitor|REPL|mcp__.*")

    def test_add_leaves_a_file_that_is_not_json_as_it_is(self):
        home = scratch(self)
        settings = settings_file(home)
        settings.parent.mkdir(parents=True)
        settings.write_text("{ not json")
        result = run_program(home, ["hook-entry", "add", "--settings", str(settings)])
        self.assertEqual(result.returncode, 1)
        self.assertEqual(settings.read_text(), "{ not json")
        self.assertEqual(os.listdir(settings.parent), ["settings.json"])

    def test_add_leaves_a_file_whose_json_is_no_object_as_it_is(self):
        home = scratch(self)
        settings = settings_file(home)
        settings.parent.mkdir(parents=True)
        settings.write_text("[]\n")
        result = run_program(home, ["hook-entry", "add", "--settings", str(settings)])
        self.assertEqual(result.returncode, 1)
        self.assertIn("left as it is", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(settings.read_text(), "[]\n")

    def test_check_tells_a_file_with_the_entries_from_one_without(self):
        home = scratch(self)
        settings = settings_file(home)
        settings.parent.mkdir(parents=True)
        settings.write_text("{}\n")
        without = run_program(home, ["hook-entry", "check", "--settings", str(settings)])
        self.assertEqual(without.returncode, 1)
        self.assertTrue(without.stdout.startswith("missing "))
        self.assertEqual(settings.read_text(), "{}\n")
        add_hook_entries(home)
        with_them = run_program(home, ["hook-entry", "check", "--settings", str(settings)])
        self.assertEqual(with_them.returncode, 0)
        self.assertTrue(with_them.stdout.startswith("ok "))

    def test_check_of_a_file_that_is_not_there_says_missing(self):
        home = scratch(self)
        result = run_program(home, ["hook-entry", "check", "--settings", str(settings_file(home))])
        self.assertEqual(result.returncode, 1)
        self.assertTrue(result.stdout.startswith("missing "))


if __name__ == "__main__":
    unittest.main()
