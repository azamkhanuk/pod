import json
import shutil
import subprocess
import unittest

from helpers import (
    REPO,
    STANDING_TEXT,
    bounded_tree,
    decision,
    environment,
    git_folder_of,
    make_work_tree,
    reason,
    run_git,
    run_program,
    run_program_in_a_removed_folder,
    scratch,
    session_start,
    shell_call,
    tool_call,
)

GH = shutil.which("gh")
ALWAYS_A_READ = ("search", "status")

EXAMPLES = [json.loads(line) for line in (REPO / "tests" / "examples.jsonl").read_text().splitlines()]
REASONS = {
    "push": "a push does not leave this machine",
    "gh": "a call of `gh`",
    "acli": "a call of `acli`",
    "az": "a call of `az`",
    "tool": "a tool of a server is let through only where its name says that it reads",
}


def refused(read_as):
    return [(row["text"], REASONS[row["comes_to"]]) for row in EXAMPLES if row["as"] == read_as and row["comes_to"] != "pass"]


def allowed(read_as):
    return [row["text"] for row in EXAMPLES if row["as"] == read_as and row["comes_to"] == "pass"]


def commands_gh_lists(home):
    listed = subprocess.run([GH, "help"], capture_output=True, text=True, env=environment(home)).stdout
    names, wanted = [], False
    for line in listed.splitlines():
        if line and not line.startswith(" "):
            wanted = line.strip() in ("CORE COMMANDS", "GITHUB ACTIONS COMMANDS", "ADDITIONAL COMMANDS")
        elif wanted and ":" in line:
            names.append(line.split(":")[0].strip())
    return names


class TheTableOfGroups(unittest.TestCase):
    @unittest.skipUnless(GH, "gh is not installed on this machine")
    def test_the_table_holds_every_command_the_installed_gh_lists(self):
        home, _, side = bounded_tree(self)
        names = commands_gh_lists(home)
        self.assertGreater(len(names), 20)
        self.assertIn("pr", names)
        for name in names:
            if name in ALWAYS_A_READ:
                continue
            with self.subTest(command=name):
                write = "sudo gh api -X POST x" if name == "api" else "sudo gh " + name + " create x"
                self.assertEqual(decision(run_program(home, stdin=shell_call(side, write))), "deny")


class BoundedSession(unittest.TestCase):
    def test_a_bounded_session_is_refused_each_push_and_each_write_through_a_program(self):
        home, _, side = bounded_tree(self)
        for command, why in refused("command"):
            with self.subTest(command=command):
                result = run_program(home, stdin=shell_call(side, command))
                self.assertEqual(result.returncode, 0)
                self.assertEqual(decision(result), "deny")
                self.assertIn(why, reason(result))

    def test_a_bounded_session_keeps_its_reads_and_its_local_commits(self):
        home, _, side = bounded_tree(self)
        for command in allowed("command"):
            with self.subTest(command=command):
                result = run_program(home, stdin=shell_call(side, command))
                self.assertEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")

    def test_a_bounded_session_is_refused_a_tool_of_a_server_that_is_not_known_to_read(self):
        home, _, side = bounded_tree(self)
        for tool, why in refused("tool"):
            with self.subTest(tool=tool):
                result = run_program(home, stdin=tool_call(side, tool, {"issue": "K-1"}))
                self.assertEqual(decision(result), "deny")
                self.assertIn(why, reason(result))
                self.assertIn("`" + tool + "`", reason(result))

    def test_a_bounded_session_keeps_a_tool_of_a_server_that_is_known_to_read(self):
        home, _, side = bounded_tree(self)
        for tool in allowed("tool"):
            with self.subTest(tool=tool):
                result = run_program(home, stdin=tool_call(side, tool, {"issue": "K-1"}))
                self.assertEqual(result.stdout, "")

    def test_the_reason_of_a_refusal_gives_the_owners_words_and_says_to_look_for_no_other_way(self):
        home, _, side = bounded_tree(self)
        result = run_program(home, stdin=shell_call(side, "git push"))
        for words in ("It should only make the local commits", "no other way", "Commit locally", "reword"):
            self.assertIn(words, reason(result))

    def test_a_push_or_a_write_is_refused_in_the_code_of_a_repl_call(self):
        home, _, side = bounded_tree(self)
        for code, why in refused("code"):
            with self.subTest(code=code):
                result = run_program(home, stdin=tool_call(side, "REPL", {"code": code}))
                self.assertEqual(decision(result), "deny")
                self.assertIn(why, reason(result))

    def test_the_code_of_a_repl_call_that_only_reads_passes(self):
        home, _, side = bounded_tree(self)
        for code in allowed("code"):
            with self.subTest(code=code):
                result = run_program(home, stdin=tool_call(side, "REPL", {"code": code}))
                self.assertEqual(result.stdout, "")

    def test_the_reason_for_a_refused_program_says_how_to_read_and_to_reword(self):
        home, _, side = bounded_tree(self)
        result = run_program(home, stdin=shell_call(side, "gh pr create"))
        for words in ("context-central fetch", "reword", "Commit locally"):
            self.assertIn(words, reason(result))

    def test_a_long_run_of_options_with_no_push_is_read_without_delay(self):
        home, _, side = bounded_tree(self)
        result = run_program(home, stdin=shell_call(side, "git " + "-C -C " * 60 + "status"))
        self.assertEqual(result.stdout, "")

    def test_a_command_that_is_no_text_is_refused_in_a_bounded_tree(self):
        home, _, side = bounded_tree(self)
        for command in (["git", "status"], 7, None):
            with self.subTest(command=command):
                result = run_program(home, stdin=tool_call(side, "Bash", {"command": command}))
                self.assertEqual(result.returncode, 0)
                self.assertEqual(decision(result), "deny")

    def test_a_call_that_names_no_folder_is_judged_by_the_folder_the_hook_runs_in(self):
        home, _, side = bounded_tree(self)
        for folder in (None, "", ["x"]):
            with self.subTest(folder=folder):
                call = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "git push"}}
                if folder is not None:
                    call["cwd"] = folder
                result = run_program(home, stdin=json.dumps(call), cwd=side)
                self.assertEqual(decision(result), "deny")

    def test_input_too_deep_to_read_is_refused_in_a_bounded_tree(self):
        home, _, side = bounded_tree(self)
        deep = "[" * 100000 + "]" * 100000
        call = '{"hook_event_name":"PreToolUse","tool_name":"mcp__github__create_issue","tool_input":' + deep + "}"
        result = run_program(home, stdin=call, cwd=side)
        self.assertEqual(result.returncode, 0, result.stderr[-300:])
        self.assertEqual(decision(result), "deny")

    def test_input_that_is_not_text_is_refused_in_a_bounded_tree(self):
        home, _, side = bounded_tree(self)
        result = run_program(home, stdin=b'{"tool_name": "Bash\xff"', cwd=side, extra={"LANG": "en_GB.UTF-8"})
        self.assertEqual(result.returncode, 0, result.stderr[-300:])
        self.assertEqual(decision(result), "deny")

    def test_a_call_whose_input_is_no_object_is_refused_in_a_bounded_tree(self):
        home, _, side = bounded_tree(self)
        result = run_program(home, stdin=tool_call(side, "Bash", "git status"))
        self.assertEqual(result.returncode, 0)
        self.assertEqual(decision(result), "deny")

    def test_json_that_is_no_object_is_refused_in_a_bounded_tree(self):
        home, _, side = bounded_tree(self)
        for stdin in ("[]", "7", '"text"', "null", "{} {}"):
            with self.subTest(stdin=stdin):
                result = run_program(home, stdin=stdin, cwd=side)
                self.assertEqual(result.returncode, 0)
                self.assertIn("the hook could not read the tool call", reason(result))

    def test_a_call_that_cannot_be_judged_is_refused_with_a_reason_of_its_own(self):
        home, _, side = bounded_tree(self)
        calls = (
            {"tool_name": "Bash"},
            {"tool_name": "Bash", "tool_input": None},
            {"tool_name": "Bash", "tool_input": 7},
            {"tool_name": 7, "tool_input": {"command": "ls"}},
            {"tool_name": "REPL", "tool_input": {"code": ["x"]}},
            {"tool_name": "Bash", "tool_input": {"command": 'echo "$(' * 5000}},
        )
        for call in calls:
            with self.subTest(call=str(call)[:80]):
                result = run_program(home, stdin=json.dumps({"hook_event_name": "PreToolUse", "cwd": str(side), **call}))
                self.assertEqual(result.returncode, 0)
                self.assertIn("the guard could not read this call, so it fails closed", reason(result))

    def test_a_field_is_judged_wherever_it_is_and_whatever_the_tool_is_called(self):
        home, _, side = bounded_tree(self)
        for tool, given in (
            ("Monitor", {"command": "git -C . push"}),
            ("REPL", {"command": "git -C . push"}),
            ("Bash", {"command": "ls", "code": "git -C . push"}),
            ("Bash", {"command": "git -C . push", "code": "ls"}),
            ("", {"command": "git -C . push"}),
            (None, {"command": "git -C . push"}),
        ):
            with self.subTest(tool=tool, given=given):
                self.assertEqual(decision(run_program(home, stdin=tool_call(side, tool, given))), "deny")

    def test_a_call_with_nothing_to_judge_passes(self):
        home, _, side = bounded_tree(self)
        for tool, given in (
            ("Monitor", {"command": "git status"}),
            ("Bash", {}),
            ("Bash", {"description": "git push"}),
            ("mcp__tracker__get_issue", None),
            ("mcp__tracker__get_issue", {"command": "git push"}),
        ):
            with self.subTest(tool=tool, given=given):
                result = run_program(home, stdin=tool_call(side, tool, given))
                self.assertEqual((result.returncode, result.stdout), (0, ""))

    def test_an_event_the_hook_is_not_about_is_told_nothing(self):
        home, _, side = bounded_tree(self)
        for event in ("Stop", "", None, 7):
            with self.subTest(event=event):
                call = {"hook_event_name": event, "tool_name": "Bash", "tool_input": {"command": "git push"}, "cwd": str(side)}
                self.assertEqual(run_program(home, stdin=json.dumps(call)).stdout, "")

    def test_where_more_than_one_folder_is_bounded_the_project_comes_first_and_the_calls_own_last(self):
        home, main, side = bounded_tree(self)
        others = {}
        for name in ("project", "started"):
            others[name] = home / name
            run_git(home, main, "worktree", "add", "-q", "--orphan", "-b", name, str(others[name]))
            text = home / "standing.md"
            bound = run_program(home, ["set", "--worktree", str(others[name]), "--text-file", str(text)])
            self.assertEqual(bound.returncode, 0, bound.stderr)
        call = shell_call(side, "git push")
        project = {"CLAUDE_PROJECT_DIR": str(others["project"])}
        marker = lambda name: "(" + str(git_folder_of(main, name) / "pod-bounds.md") + ")"
        self.assertIn(marker("project"), reason(run_program(home, stdin=call, cwd=others["started"], extra=project)))
        self.assertIn(marker("started"), reason(run_program(home, stdin=call, cwd=others["started"])))
        self.assertIn(marker("side"), reason(run_program(home, stdin=call)))

    def test_a_folder_whose_git_file_cannot_be_read_is_passed_over_and_the_next_is_looked_at(self):
        home, _, side = bounded_tree(self)
        broken = home / "broken"
        broken.mkdir()
        (broken / ".git").write_bytes(b"\xff\xfe")
        project = {"CLAUDE_PROJECT_DIR": str(broken)}
        self.assertEqual(decision(run_program(home, stdin=shell_call(side, "git push"), extra=project)), "deny")
        quiet = run_program(home, stdin=shell_call(broken, "git push"), extra=project)
        self.assertEqual((quiet.returncode, quiet.stdout, quiet.stderr), (0, "", ""))

    def test_a_git_file_that_names_no_folder_ends_the_search_of_the_folders_above_it(self):
        home, _, side = bounded_tree(self)
        inner = side / "inner"
        inner.mkdir()
        (inner / ".git").write_text("not a git file\n")
        self.assertEqual(run_program(home, stdin=shell_call(inner, "git push")).stdout, "")

    def test_a_git_file_may_end_its_line_as_windows_does_and_name_a_folder_from_its_own(self):
        home, main, side = bounded_tree(self)
        (side / ".git").write_bytes(b"gitdir:  ../main/./.git/worktrees/../worktrees/side \r\n")
        marker = str(git_folder_of(main) / "pod-bounds.md")
        self.assertIn("(" + marker + ")", reason(run_program(home, stdin=shell_call(side, "git push"))))

    def test_a_session_is_bounded_from_a_folder_inside_the_work_tree(self):
        home, _, side = bounded_tree(self)
        inner = side / "src" / "deep"
        inner.mkdir(parents=True)
        result = run_program(home, stdin=shell_call(inner, "git push"))
        self.assertEqual(decision(result), "deny")

    def test_a_session_is_bounded_by_its_project_folder_when_its_working_folder_is_elsewhere(self):
        home, main, side = bounded_tree(self)
        result = run_program(
            home,
            stdin=shell_call(main, "git push"),
            extra={"CLAUDE_PROJECT_DIR": str(side)},
        )
        self.assertEqual(decision(result), "deny")

    def test_a_command_of_a_megabyte_is_read_to_its_end(self):
        home, _, side = bounded_tree(self)
        long_text = "echo " + "a" * 1_000_000
        quiet = run_program(home, stdin=shell_call(side, long_text))
        self.assertEqual(quiet.stdout, "")
        loud = run_program(home, stdin=shell_call(side, long_text + " && git push"))
        self.assertEqual(decision(loud), "deny")

    def test_a_megabyte_of_short_words_or_of_substitutions_is_read_to_its_end_in_seconds(self):
        home, _, side = bounded_tree(self)
        long_texts = {
            "words": "echo " + "a " * 500_000,
            "programs": "echo " + "gh -a " * 170_000,
            "calls of one group": "echo " + "gh api x " * 110_000,
            "chains of subcommands": "echo " + "az repos list " * 70_000,
            "substitutions": "$(a " * 200_000 + ")" * 200_000,
            "open quotes": 'echo "' + "$( " * 300_000 + '"',
            "programs found in quotes": "echo " + '"$(command -v ls 2>/dev/null)" ' * 35_000,
            "one long substitution in quotes": 'echo "$(' + "a " * 500_000 + ')"',
        }
        for name, long_text in long_texts.items():
            with self.subTest(name=name):
                loud = run_program(home, stdin=shell_call(side, long_text + "\ngit -C . push"), timeout=20)
                self.assertEqual(decision(loud), "deny")

    def test_input_that_cannot_be_read_is_refused_where_the_process_sits_in_a_bounded_tree(self):
        home, _, side = bounded_tree(self)
        for stdin in ("", "not json"):
            with self.subTest(stdin=stdin):
                result = run_program(home, stdin=stdin, cwd=side)
                self.assertEqual(decision(result), "deny")

    def test_input_that_cannot_be_read_is_refused_where_the_project_folder_is_bounded(self):
        home, _, side = bounded_tree(self)
        result = run_program(home, stdin="not json", extra={"CLAUDE_PROJECT_DIR": str(side)})
        self.assertEqual(decision(result), "deny")

    def test_a_hook_started_in_a_folder_that_has_been_removed_still_judges_by_the_calls_own_folder(self):
        home, _, side = bounded_tree(self)
        result = run_program_in_a_removed_folder(home, shell_call(side, "git push"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(decision(result), "deny")

    def test_a_hook_started_in_a_removed_folder_still_judges_by_the_project_folder_where_the_call_names_none(self):
        home, _, side = bounded_tree(self)
        for folder in (7, "relative/folder", "a\u0000b"):
            with self.subTest(folder=folder):
                call = tool_call(folder, "Bash", {"command": "git push"}) if isinstance(folder, str) else json.dumps(
                    {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "git push"}, "cwd": folder}
                )
                result = run_program_in_a_removed_folder(home, call, extra={"CLAUDE_PROJECT_DIR": str(side)})
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(decision(result), "deny")

    def test_a_session_start_in_a_bounded_tree_is_given_the_standing_text(self):
        home, _, side = bounded_tree(self)
        result = run_program(home, stdin=session_start(side))
        answer = json.loads(result.stdout)["hookSpecificOutput"]
        self.assertEqual(answer["hookEventName"], "SessionStart")
        self.assertEqual(answer["additionalContext"], STANDING_TEXT)

    def test_a_marker_whose_lines_end_as_on_windows_is_given_with_plain_line_ends(self):
        home, main, side = bounded_tree(self)
        (git_folder_of(main) / "pod-bounds.md").write_bytes(b"one\r\ntwo\rthree \xc3\xa9")
        answer = json.loads(run_program(home, stdin=session_start(side)).stdout)["hookSpecificOutput"]
        self.assertEqual(answer["additionalContext"].encode(), b"one\ntwo\nthree \xc3\xa9")

    def test_a_marker_that_cannot_be_read_gives_a_session_nothing(self):
        home, main, side = bounded_tree(self)
        marker = git_folder_of(main) / "pod-bounds.md"
        marker.chmod(0)
        shut = run_program(home, stdin=session_start(side))
        self.assertEqual((shut.returncode, shut.stdout), (0, ""))
        marker.chmod(0o644)
        marker.write_bytes(b"\xff\xfe")
        not_text = run_program(home, stdin=session_start(side))
        self.assertEqual((not_text.returncode, not_text.stdout), (1, ""))


class UnboundedSession(unittest.TestCase):
    def test_a_hook_started_in_a_removed_folder_says_nothing_where_nothing_is_bounded(self):
        home = scratch(self)
        _, side = make_work_tree(home)
        for folder in (str(side), "relative/folder", "a\u0000b"):
            with self.subTest(folder=folder):
                result = run_program_in_a_removed_folder(home, shell_call(folder, "git push"))
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def test_a_session_outside_a_bounded_tree_is_told_nothing_of_a_push(self):
        home = scratch(self)
        _, side = make_work_tree(home)
        result = run_program(home, stdin=shell_call(side, "git push origin main"))
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")

    def test_the_main_checkout_of_a_bounded_tree_is_not_bounded(self):
        home, main, _ = bounded_tree(self)
        result = run_program(home, stdin=shell_call(main, "git push"))
        self.assertEqual(result.stdout, "")

    def test_a_session_start_outside_a_bounded_tree_is_given_nothing(self):
        home = scratch(self)
        _, side = make_work_tree(home)
        result = run_program(home, stdin=session_start(side))
        self.assertEqual(result.stdout, "")

    def test_input_that_cannot_be_read_passes_where_nothing_is_bounded(self):
        home = scratch(self)
        _, side = make_work_tree(home)
        result = run_program(home, stdin="", cwd=side)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")

    def test_a_call_whose_input_is_no_object_passes_where_nothing_is_bounded(self):
        home = scratch(self)
        _, side = make_work_tree(home)
        result = run_program(home, stdin=tool_call(side, "Bash", "git push"))
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")

    def test_a_tree_is_no_longer_bounded_once_its_marker_is_cleared(self):
        home, _, side = bounded_tree(self)
        cleared = run_program(home, ["clear", "--worktree", str(side)])
        self.assertEqual(cleared.returncode, 0)
        result = run_program(home, stdin=shell_call(side, "git push"))
        self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
