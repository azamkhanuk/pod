import json
import os
import unittest

from helpers import REPO, run_install, scratch, settings_file

LINKS = {
    ".agents/skills/pod": str(REPO / "skills" / "pod"),
    ".claude/skills/pod": "../../.agents/skills/pod",
    ".copilot/skills/pod": "../../.agents/skills/pod",
    ".claude/hooks/pod-bounds.py": str(REPO / "hooks" / "pod-bounds.py"),
}


def holds_entries(settings):
    hooks = json.loads(settings.read_text()).get("hooks", {})
    return all(
        any("pod-bounds.py" in hook["command"] for entry in hooks.get(event, []) for hook in entry["hooks"])
        for event in ("PreToolUse", "SessionStart")
    )


class Install(unittest.TestCase):
    def test_an_empty_home_folder_gets_the_four_links_and_the_hook_entries(self):
        home = scratch(self)
        result = run_install(home)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for place, target in LINKS.items():
            with self.subTest(place=place):
                self.assertEqual(os.readlink(home / place), target)
        self.assertTrue(holds_entries(settings_file(home)))
        self.assertEqual(result.stdout.splitlines()[-1], "All good.")

    def test_each_place_a_host_looks_in_reaches_the_skills_own_file(self):
        home = scratch(self)
        run_install(home)
        for place in (".agents/skills/pod", ".claude/skills/pod", ".copilot/skills/pod"):
            with self.subTest(place=place):
                self.assertTrue((home / place / "SKILL.md").samefile(REPO / "skills/pod/SKILL.md"))

    def test_the_check_passes_after_an_install_and_changes_nothing(self):
        home = scratch(self)
        run_install(home)
        before = settings_file(home).read_bytes()
        result = run_install(home, ["--check"])
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(result.stdout.splitlines()[-1], "All good.")
        self.assertTrue(all(line.startswith("ok ") for line in result.stdout.splitlines()[:-1]))
        self.assertEqual(settings_file(home).read_bytes(), before)

    def test_the_check_of_an_empty_home_folder_names_what_is_missing_and_makes_nothing(self):
        home = scratch(self)
        result = run_install(home, ["--check"])
        self.assertEqual(result.returncode, 1)
        missing = [line for line in result.stdout.splitlines() if line.startswith("missing ")]
        self.assertEqual(len(missing), 5)
        self.assertEqual(os.listdir(home), [])

    def test_the_check_names_the_one_link_that_is_gone(self):
        home = scratch(self)
        run_install(home)
        os.remove(home / ".copilot/skills/pod")
        result = run_install(home, ["--check"])
        self.assertEqual(result.returncode, 1)
        missing = [line for line in result.stdout.splitlines() if line.startswith("missing ")]
        self.assertEqual(len(missing), 1)
        self.assertIn(".copilot/skills/pod", missing[0])

    def test_a_second_install_says_ok_of_everything_and_writes_nothing(self):
        home = scratch(self)
        run_install(home)
        before = settings_file(home).read_bytes()
        listing = sorted(os.listdir(home / ".claude"))
        result = run_install(home)
        self.assertEqual(result.returncode, 0)
        self.assertTrue(all(line.startswith("ok ") for line in result.stdout.splitlines()[:-1]))
        self.assertEqual(settings_file(home).read_bytes(), before)
        self.assertEqual(sorted(os.listdir(home / ".claude")), listing)

    def test_something_else_at_a_links_place_is_left_and_named(self):
        home = scratch(self)
        own = home / ".claude/skills/pod"
        own.mkdir(parents=True)
        (own / "SKILL.md").write_text("mine\n")
        result = run_install(home)
        self.assertEqual(result.returncode, 1)
        self.assertEqual((own / "SKILL.md").read_text(), "mine\n")
        self.assertIn(".claude/skills/pod", result.stdout)
        self.assertNotEqual(result.stdout.splitlines()[-1], "All good.")

    def test_a_settings_file_that_is_not_json_is_left_and_named(self):
        home = scratch(self)
        settings = settings_file(home)
        settings.parent.mkdir(parents=True)
        settings.write_text("{ not json")
        result = run_install(home)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(settings.read_text(), "{ not json")
        self.assertIn("settings.json", result.stdout + result.stderr)

    def test_a_second_settings_folder_gets_the_hook_entries_too(self):
        home = scratch(self)
        other = home / "other profile"
        other.mkdir()
        result = run_install(home, ["--config-dir", str(other)])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(holds_entries(other / "settings.json"))
        checked = run_install(home, ["--check", "--config-dir", str(other)])
        self.assertEqual(checked.returncode, 0)

    def test_a_flag_it_does_not_know_is_a_usage_error(self):
        home = scratch(self)
        result = run_install(home, ["--force"])
        self.assertEqual(result.returncode, 2)
        self.assertEqual(os.listdir(home), [])


if __name__ == "__main__":
    unittest.main()
