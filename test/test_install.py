import json
import os
import shutil
import subprocess
import unittest

from helpers import REPO, run_install, scratch, settings_file

LINKS = {
    ".agents/skills/pod": str(REPO / "skills" / "pod"),
    ".claude/skills/pod": "../../.agents/skills/pod",
    ".copilot/skills/pod": "../../.agents/skills/pod",
}
PROGRAM_PLACE = ".claude/hooks/pod-bounds.py"
PROGRAM_SOURCE = REPO / "hooks" / "pod-bounds.py"


def holds_entries(settings):
    hooks = json.loads(settings.read_text()).get("hooks", {})
    return all(
        any("pod-bounds.py" in hook["command"] for entry in hooks.get(event, []) for hook in entry["hooks"])
        for event in ("PreToolUse", "SessionStart")
    )


class Install(unittest.TestCase):
    def test_an_empty_home_folder_gets_the_three_links_the_program_and_the_hook_entries(self):
        home = scratch(self)
        result = run_install(home)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for place, target in LINKS.items():
            with self.subTest(place=place):
                self.assertEqual(os.readlink(home / place), target)
        installed = home / PROGRAM_PLACE
        self.assertFalse(installed.is_symlink())
        self.assertEqual(installed.read_bytes(), PROGRAM_SOURCE.read_bytes())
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

    def test_the_check_says_the_installed_program_differs_once_it_is_out_of_date_and_an_install_mends_it(self):
        home = scratch(self)
        run_install(home)
        installed = home / PROGRAM_PLACE
        installed.write_text("an older program\n")
        checked = run_install(home, ["--check"])
        self.assertEqual(checked.returncode, 1)
        self.assertIn("differs " + str(installed), checked.stdout)
        self.assertEqual(installed.read_text(), "an older program\n")
        mended = run_install(home)
        self.assertEqual(mended.returncode, 0)
        self.assertEqual(installed.read_bytes(), PROGRAM_SOURCE.read_bytes())

    def test_a_link_left_at_the_programs_place_by_an_older_install_becomes_a_copy(self):
        home = scratch(self)
        installed = home / PROGRAM_PLACE
        installed.parent.mkdir(parents=True)
        os.symlink(PROGRAM_SOURCE, installed)
        result = run_install(home)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertFalse(installed.is_symlink())
        self.assertEqual(installed.read_bytes(), PROGRAM_SOURCE.read_bytes())

    def test_the_check_says_a_link_is_broken_where_what_it_points_at_is_gone(self):
        home = scratch(self)
        run_install(home)
        os.remove(home / ".agents/skills/pod")
        result = run_install(home, ["--check"])
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing " + str(home / ".agents/skills/pod"), result.stdout)
        self.assertIn("broken " + str(home / ".claude/skills/pod"), result.stdout)
        self.assertIn("broken " + str(home / ".copilot/skills/pod"), result.stdout)

    def test_a_second_settings_folder_that_is_not_there_is_named_and_not_made(self):
        home = scratch(self)
        mistyped = home / "no such profile"
        result = run_install(home, ["--config-dir", str(mistyped)])
        self.assertEqual(result.returncode, 1)
        self.assertIn("no such folder " + str(mistyped), result.stdout)
        self.assertFalse(mistyped.exists())
        self.assertNotEqual(result.stdout.splitlines()[-1], "All good.")

    def test_a_python_that_is_not_there_is_named_and_nothing_is_made(self):
        home = scratch(self)
        result = run_install(home, extra={"POD_PYTHON": str(home / "no-python")})
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.strip(), "missing " + str(home / "no-python"))
        self.assertEqual(os.listdir(home), [])

    def test_a_checkout_that_lacks_the_program_changes_nothing_and_leaves_the_installed_copy(self):
        home = scratch(self)
        run_install(home)
        installed = home / PROGRAM_PLACE
        before = installed.read_bytes()
        bare = home / "a checkout of another branch"
        bare.mkdir()
        shutil.copy(REPO / "install.sh", bare / "install.sh")
        result = subprocess.run(
            ["/bin/sh", str(bare / "install.sh")],
            capture_output=True,
            text=True,
            env={"PATH": os.environ["PATH"], "HOME": str(home)},
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing " + str(bare.resolve() / "hooks" / "pod-bounds.py"), result.stdout)
        self.assertEqual(installed.read_bytes(), before)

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

    def test_a_second_settings_folder_given_as_an_empty_word_is_named_and_nothing_is_made(self):
        home = scratch(self)
        result = run_install(home, ["--config-dir", ""])
        self.assertEqual(result.returncode, 1)
        self.assertIn("--config-dir", result.stdout)
        self.assertEqual(os.listdir(home), [])

    def test_something_in_the_way_at_the_programs_place_is_named_and_no_hook_entry_is_added(self):
        home = scratch(self)
        other = home / "other profile"
        other.mkdir()
        in_the_way = home / PROGRAM_PLACE
        in_the_way.mkdir(parents=True)
        result = run_install(home, ["--config-dir", str(other)])
        self.assertEqual(result.returncode, 1)
        self.assertIn("in the way " + str(in_the_way), result.stdout)
        self.assertFalse(settings_file(home).exists())
        self.assertFalse((other / "settings.json").exists())
        self.assertNotEqual(result.stdout.splitlines()[-1], "All good.")

    def test_a_link_to_a_folder_at_the_programs_place_is_in_the_way_as_a_folder_is(self):
        home = scratch(self)
        elsewhere = home / "a folder elsewhere"
        elsewhere.mkdir()
        in_the_way = home / PROGRAM_PLACE
        in_the_way.parent.mkdir(parents=True)
        os.symlink(elsewhere, in_the_way)
        result = run_install(home)
        self.assertEqual(result.returncode, 1)
        self.assertIn("in the way " + str(in_the_way), result.stdout)
        self.assertEqual(os.listdir(elsewhere), [])
        self.assertFalse(settings_file(home).exists())

    def test_a_copy_that_fails_leaves_the_older_copy_whole_and_adds_no_hook_entry(self):
        home = scratch(self)
        installed = home / PROGRAM_PLACE
        installed.parent.mkdir(parents=True)
        installed.write_text("an older copy\n")
        installed.parent.chmod(0o555)
        self.addCleanup(installed.parent.chmod, 0o755)
        result = run_install(home)
        self.assertEqual(result.returncode, 1)
        self.assertIn("pod-bounds.py", result.stderr)
        self.assertEqual(installed.read_text(), "an older copy\n")
        self.assertFalse(settings_file(home).exists())

    def test_the_program_is_put_in_place_by_a_rename_and_never_written_over(self):
        home = scratch(self)
        run_install(home)
        installed = home / PROGRAM_PLACE
        with open(installed, "w") as older:
            older.write("an older copy\n")
        before = os.stat(installed).st_ino
        result = run_install(home)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(installed.read_bytes(), PROGRAM_SOURCE.read_bytes())
        self.assertNotEqual(os.stat(installed).st_ino, before)
        self.assertEqual(sorted(os.listdir(installed.parent)), ["pod-bounds.py"])

    def test_a_checkout_that_lacks_the_skills_file_is_named_and_nothing_is_made(self):
        home = scratch(self)
        partial = home / "checkout"
        (partial / "hooks").mkdir(parents=True)
        shutil.copy(REPO / "install.sh", partial / "install.sh")
        shutil.copy(PROGRAM_SOURCE, partial / "hooks" / "pod-bounds.py")
        result = subprocess.run(
            ["/bin/sh", str(partial / "install.sh")],
            capture_output=True,
            text=True,
            env={"PATH": os.environ["PATH"], "HOME": str(home)},
        )
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.strip(), "missing " + str(partial / "skills" / "pod" / "SKILL.md"))
        self.assertEqual(os.listdir(home), ["checkout"])

    def test_a_flag_it_does_not_know_is_a_usage_error(self):
        home = scratch(self)
        result = run_install(home, ["--force"])
        self.assertEqual(result.returncode, 2)
        self.assertEqual(os.listdir(home), [])


if __name__ == "__main__":
    unittest.main()
