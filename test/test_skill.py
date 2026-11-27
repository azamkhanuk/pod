import json
import os
import re
import shutil
import subprocess
import unittest

from helpers import PROGRAM, PYTHON, REPO, scratch

SKILL = REPO / "skills" / "pod" / "SKILL.md"
REFERENCES = SKILL.parent / "references"
TEXTS = [SKILL] + sorted(REFERENCES.glob("*.md"))
ORCA = shutil.which("orca") or "/Applications/Orca.app/Contents/Resources/bin/orca"
CODE_SPAN = re.compile(r"`([^`\n]+)`")


def head():
    lines = SKILL.read_text().split("\n")
    end = lines.index("---", 1)
    return dict(line.split(": ", 1) for line in lines[1:end])


def commands_named(program):
    found = set()
    for text in TEXTS:
        for span in CODE_SPAN.findall(text.read_text()):
            words = span.split()
            if words[:1] != [program]:
                continue
            command = []
            for word in words[1:]:
                if not re.match(r"^[a-z][a-z-]*$", word):
                    break
                command.append(word)
            if command:
                found.add(tuple(command))
    return sorted(found)


class Head(unittest.TestCase):
    def test_the_name_is_the_folders_and_is_one_the_open_format_takes(self):
        name = head()["name"]
        self.assertEqual(name, SKILL.parent.name)
        self.assertRegex(name, r"^[a-z0-9]+(-[a-z0-9]+)*$")
        self.assertLessEqual(len(name), 64)

    def test_the_description_says_that_only_the_person_starts_it(self):
        description = head()["description"]
        self.assertIn("Only the person starts it", description)
        self.assertIn("Never start it yourself", description)
        self.assertLessEqual(len(description), 1024)

    def test_the_head_keeps_a_model_from_starting_it(self):
        self.assertEqual(head()["disable-model-invocation"], "true")

    def test_the_head_says_what_is_typed_after_the_name(self):
        self.assertTrue(head()["argument-hint"].strip())


class WhatTheTextsName(unittest.TestCase):
    def test_each_reference_file_the_skill_names_is_there(self):
        named = set(re.findall(r"references/([a-z-]+\.md)", SKILL.read_text()))
        self.assertEqual(named, {path.name for path in REFERENCES.glob("*.md")})

    def test_each_command_of_the_bounds_program_the_texts_name_is_one_it_has(self):
        named = set()
        for text in TEXTS:
            named.update(re.findall(r"pod-bounds\.py ([a-z-]+)", text.read_text()))
        self.assertTrue(named)
        for command in sorted(named):
            with self.subTest(command=command):
                result = subprocess.run([PYTHON, "-I", str(PROGRAM), command, "--help"], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(shutil.which(ORCA), "Orca's program is not on this machine")
    def test_each_command_of_orca_the_texts_name_is_one_the_installed_orca_has(self):
        named = commands_named("orca")
        self.assertTrue(named)
        for command in named:
            with self.subTest(command=" ".join(command)):
                result = subprocess.run([ORCA, *command, "--help"], capture_output=True, text=True)
                self.assertNotIn("Unknown command", result.stdout + result.stderr)
                self.assertEqual(result.returncode, 0)

    @unittest.skipUnless(shutil.which("context-central"), "the plugin's command is not on the path")
    def test_each_command_of_the_plugin_the_texts_name_is_one_it_lists(self):
        listed = subprocess.run(["context-central", "--help"], capture_output=True, text=True).stdout
        named = commands_named("context-central")
        self.assertTrue(named)
        for command in named:
            with self.subTest(command=command[0]):
                self.assertRegex(listed, r"(?m)^\s+" + re.escape(command[0]) + r"\s")


class WhatThePluginPrints(unittest.TestCase):
    @unittest.skipUnless(shutil.which("context-central"), "the plugin's command is not on the path")
    def test_a_folder_no_map_covers_gets_the_line_the_skill_looks_for_and_a_dry_run_that_makes_nothing(self):
        folder = scratch(self)
        where = subprocess.run(["context-central", "where"], capture_output=True, text=True, cwd=folder)
        self.assertIn("no context map found", where.stdout + where.stderr)
        self.assertIn("no context map found", SKILL.read_text())
        dry = subprocess.run(["context-central", "init", "--plain", "--dry-run"], capture_output=True, text=True, cwd=folder)
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertIn("plain map", dry.stdout)
        self.assertEqual(os.listdir(folder), [])

    @unittest.skipUnless(shutil.which(ORCA), "Orca's program is not on this machine")
    def test_orcas_status_names_the_state_of_its_runtime(self):
        result = subprocess.run([ORCA, "status", "--json"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("state", json.loads(result.stdout)["result"]["runtime"])


if __name__ == "__main__":
    unittest.main()
