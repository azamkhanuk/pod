import json
import os
import subprocess
import unittest

from helpers import PYTHON, REPO, environment, scratch

OLD_HOOK = {"type": "command", "command": '/usr/bin/python3 -I "$HOME/.claude/hooks/pod-bounds.py"'}
THEIR_HOOK = {"type": "command", "command": "their-guard"}


def old_install(test):
    home = scratch(test)
    checkout = home / "old checkout" / "skills" / "pod"
    checkout.mkdir(parents=True)
    for folder in (".agents", ".claude", ".copilot"):
        (home / folder / "skills").mkdir(parents=True)
    os.symlink(checkout, home / ".agents" / "skills" / "pod")
    os.symlink("../../.agents/skills/pod", home / ".claude" / "skills" / "pod")
    os.symlink("../../.agents/skills/pod", home / ".copilot" / "skills" / "pod")
    (home / ".claude" / "hooks").mkdir()
    (home / ".claude" / "hooks" / "pod-bounds.py").write_text("the old program\n")
    write_settings(home / ".claude" / "settings.json", with_old_entries({"model": "sonnet"}))
    return home


def with_old_entries(data):
    hooks = {
        "PreToolUse": [
            {"matcher": "Bash", "hooks": [THEIR_HOOK]},
            {"matcher": "Bash|Monitor|REPL|mcp__.*", "hooks": [OLD_HOOK]},
        ],
        "SessionStart": [{"matcher": "startup|resume|clear|compact", "hooks": [OLD_HOOK]}],
    }
    return dict(data, hooks=hooks)


def write_settings(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


def remove(home, *words):
    return subprocess.run(
        [PYTHON, "-I", str(REPO / "scripts" / "remove-old-install.py"), *words],
        capture_output=True,
        text=True,
        cwd=str(home),
        env=environment(home),
    )


class RemovingTheOldInstall(unittest.TestCase):
    def test_the_links_and_the_hook_entries_go_and_everything_else_in_the_settings_stays(self):
        home = old_install(self)
        result = remove(home)
        self.assertEqual(result.returncode, 0, result.stderr)
        for folder in (".agents", ".claude", ".copilot"):
            self.assertEqual(os.listdir(home / folder / "skills"), [])
        self.assertEqual(
            json.loads((home / ".claude" / "settings.json").read_text()),
            {"model": "sonnet", "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [THEIR_HOOK]}]}},
        )

    def test_the_old_program_is_left_for_sessions_that_are_open(self):
        home = old_install(self)
        result = remove(home)
        self.assertTrue((home / ".claude" / "hooks" / "pod-bounds.py").exists())
        self.assertIn("sessions open now may still call it", result.stdout)

    def test_the_settings_are_copied_beside_the_file_before_they_change(self):
        home = old_install(self)
        settings = home / ".claude" / "settings.json"
        before = settings.read_bytes()
        remove(home)
        copy, = settings.parent.glob("settings.json.bak-*")
        self.assertEqual(copy.read_bytes(), before)

    def test_another_programs_hook_in_an_entry_shared_with_the_old_one_stays(self):
        home = old_install(self)
        settings = home / ".claude" / "settings.json"
        write_settings(settings, {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [OLD_HOOK, THEIR_HOOK]}]}})
        remove(home)
        self.assertEqual(json.loads(settings.read_text()), {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [THEIR_HOOK]}]}})

    def test_a_second_settings_folder_is_cleaned_where_it_is_named(self):
        home = old_install(self)
        other = home / "second profile"
        other.mkdir()
        write_settings(other / "settings.json", with_old_entries({}))
        self.assertEqual(remove(home, "--config-dir", str(other)).returncode, 0)
        self.assertNotIn("pod-bounds", (other / "settings.json").read_text())

    def test_a_settings_file_that_is_a_link_stays_a_link_and_the_file_it_leads_to_keeps_its_mode(self):
        home = old_install(self)
        settings = home / ".claude" / "settings.json"
        kept = home / "dotfiles.json"
        os.replace(settings, kept)
        kept.chmod(0o600)
        os.symlink(kept, settings)
        remove(home)
        self.assertTrue(settings.is_symlink())
        self.assertNotIn("pod-bounds", kept.read_text())
        self.assertEqual(kept.stat().st_mode & 0o777, 0o600)

    def test_settings_that_cannot_be_read_are_left_and_nothing_else_is_removed(self):
        home = old_install(self)
        settings = home / ".claude" / "settings.json"
        settings.write_text("{ not json")
        result = remove(home)
        self.assertEqual(result.returncode, 1)
        self.assertIn(str(settings), result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(settings.read_text(), "{ not json")
        self.assertTrue((home / ".claude" / "skills" / "pod").is_symlink())

    def test_a_skill_of_the_same_name_that_is_no_link_of_the_old_install_is_left(self):
        home = old_install(self)
        place = home / ".claude" / "skills" / "pod"
        place.unlink()
        place.mkdir()
        self.assertEqual(remove(home).returncode, 0)
        self.assertTrue(place.is_dir())

    def test_a_second_run_changes_nothing(self):
        home = old_install(self)
        remove(home)
        settings = home / ".claude" / "settings.json"
        before = (settings.read_bytes(), sorted(os.listdir(settings.parent)))
        self.assertEqual(remove(home).returncode, 0)
        self.assertEqual((settings.read_bytes(), sorted(os.listdir(settings.parent))), before)


if __name__ == "__main__":
    unittest.main()
