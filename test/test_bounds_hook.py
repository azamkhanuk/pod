import json
import unittest

from helpers import (
    STANDING_TEXT,
    bounded_tree,
    decision,
    make_work_tree,
    run_program,
    scratch,
    session_start,
    shell_call,
    tool_call,
)

REFUSED_COMMANDS = [
    "git push",
    "git push origin main",
    "git -C . push origin work",
    "git -c core.editor=vi push",
    "git --git-dir /x/repo push",
    "git --work-tree /srv/tree push",
    'git -C "/a folder/repo" push',
    "cd /elsewhere && git push",
    "sh -c 'git push'",
    "FOO=1 git push",
    'git commit -m "then git push it"',
    "git send-pack origin",
    "gh pr create --fill",
    "gh pr comment 5 --body done",
    "gh issue comment 3 -b noted",
    "gh pr merge 5",
    "gh api -X POST repos/o/r/issues",
    "gh api --method=PATCH repos/o/r/issues/1",
    "gh api repos/o/r/issues -f title=x",
    "gh release create v1",
    "gh repo create x",
    "gh workflow run ci",
    "/opt/homebrew/bin/gh pr create",
    "gh auth login",
    "npm test && gh pr create",
    "acli jira workitem comment create --key K-1 --body x",
    "acli jira workitem transition --key K-1",
    "acli jira workitem create",
    "az repos pr create",
    "az boards work-item update --id 1",
    "gh api \\\n  --method POST \\\n  /repos/o/r/issues/5/comments \\\n  -f body='done'",
    "gh api repos/o/r/issues/5/comments \\\n  -f body=x",
    'gh api -H "Accept: application/vnd.github+json; charset=utf-8" -X POST repos/o/r/issues',
    "gh api -iX DELETE repos/o/r/git/refs/heads/x",
    "gh api --input body.json repos/o/r/issues",
    "gh api --field title=x repos/o/r/issues",
    "gh api --raw-field title=x repos/o/r/issues",
    "gh api -F title=x repos/o/r/issues",
    "gh api -XPOST repos/o/r/issues",
    "gh api --method POST repos/o/r/issues",
    "git -C $(git rev-parse --show-toplevel) push",
    "git -C /a\\ b push",
    'git -c http.extraheader="AUTHORIZATION: bearer x" push',
    'git --git-dir="/a b/.git" push',
    "git -C /x \\\n  push origin work",
    "git subtree push --prefix docs origin pages",
    "git lfs push origin main",
    "sudo -u bob gh pr create",
    "env -u GH_HOST gh pr comment 5 -b x",
    "xargs gh issue comment",
    'bash -lc "gh pr create --fill"',
    'echo "$(gh pr create --fill)"',
    "if true; then gh pr create; fi",
    "(cd /tmp && gh pr merge 5)",
    'echo "run git push later"',
    "git pu\\\nsh origin main",
]

REFUSED_CODE = [
    'spawnSync("git", ["push"])',
    'subprocess.run(["git", "push"])',
    "await $`git -C ${dir} push`",
    'execFileSync("gh", ["pr", "create", "--fill"])',
    "import subprocess; subprocess.run('git push', shell=True)",
]

ALLOWED_CODE = [
    "const r = await $`gh pr view 5`; console.log(r.stdout)",
    'const out = await $`git status --short`; ({out, note: "nothing pushed"})',
]

ALLOWED_COMMANDS = [
    "git status",
    'git commit -m "fix: a thing"',
    "git log --oneline",
    "git -C . diff",
    "git fetch origin",
    "git stash push -m later",
    "gh pr view 12",
    "gh pr list",
    "gh pr diff 12",
    "gh pr checks 12",
    "gh issue view 3 --comments",
    "gh api repos/o/r/contents/README.md",
    "gh api -X GET repos/o/r/pulls",
    "gh search issues widget",
    "gh auth status",
    "gh --version",
    "command -v gh",
    "gh run list",
    "acli jira workitem view K-1 --json",
    'acli jira workitem search --jql "project = K"',
    "az boards work-item show --id 1",
    "az repos pr list",
    "az boards query --wiql x",
    "context-central fetch ticket --item thing",
    "npm test",
    "ls",
    'rg -n "gh" lib',
    'git commit -m "fix: say that gh is optional"',
    'echo "use gh to read"',
    "ls ~/src/gh -la",
    'git commit -m "feat: add push notifications"',
    "git branch push-fix",
    "git checkout feature/push",
    "git config push.default current",
    "git -C . stash push -m later",
    "gh repo view",
    "gh release list",
    "gh workflow list",
    "gh label list",
    "gh pr status",
    "gh pr list --json number,title",
    'gh api -H "Accept: application/vnd.github+json" repos/o/r/pulls',
    "gh api --paginate repos/o/r/issues",
    "gh api --method GET repos/o/r/pulls",
    "gh api -XGET repos/o/r/pulls",
    'gh api repos/o/r/pulls --jq "-1 * .[0].number"',
]

REFUSED_TOOLS = [
    "mcp__atlassian__addCommentToJiraIssue",
    "mcp__atlassian__createJiraIssue",
    "mcp__atlassian__editJiraIssue",
    "mcp__atlassian__transitionJiraIssue",
    "mcp__claude_ai_Atlassian__UpdateJiraIssue",
    "mcp__github__create_pull_request",
    "mcp__github__merge_pull_request",
    "mcp__github__update_issue",
    "mcp__github__delete_branch",
    "mcp__github__push_files",
    "mcp__tracker__CREATE_ISSUE",
]

ALLOWED_TOOLS = [
    "mcp__atlassian__getJiraIssue",
    "mcp__atlassian__searchJiraIssuesUsingJql",
    "mcp__github__get_pull_request",
    "mcp__github__list_issues",
    "mcp__places__address_lookup",
    "mcp__github__updates_feed",
]


class BoundedSession(unittest.TestCase):
    def test_a_bounded_session_is_refused_each_push_and_each_write_through_a_program(self):
        home, _, side = bounded_tree(self)
        for command in REFUSED_COMMANDS:
            with self.subTest(command=command):
                result = run_program(home, stdin=shell_call(side, command))
                self.assertEqual(result.returncode, 0)
                self.assertEqual(decision(result), "deny")

    def test_a_bounded_session_keeps_its_reads_and_its_local_commits(self):
        home, _, side = bounded_tree(self)
        for command in ALLOWED_COMMANDS:
            with self.subTest(command=command):
                result = run_program(home, stdin=shell_call(side, command))
                self.assertEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")

    def test_a_bounded_session_is_refused_a_tool_of_a_server_that_writes(self):
        home, _, side = bounded_tree(self)
        for tool in REFUSED_TOOLS:
            with self.subTest(tool=tool):
                result = run_program(home, stdin=tool_call(side, tool, {"issue": "K-1"}))
                self.assertEqual(decision(result), "deny")

    def test_a_bounded_session_keeps_a_tool_of_a_server_that_reads(self):
        home, _, side = bounded_tree(self)
        for tool in ALLOWED_TOOLS:
            with self.subTest(tool=tool):
                result = run_program(home, stdin=tool_call(side, tool, {"issue": "K-1"}))
                self.assertEqual(result.stdout, "")

    def test_the_reason_of_a_refusal_gives_the_owners_words_and_says_to_look_for_no_other_way(self):
        home, _, side = bounded_tree(self)
        result = run_program(home, stdin=shell_call(side, "git push"))
        reason = json.loads(result.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("It should only make the local commits", reason)
        self.assertIn("no other way", reason)
        self.assertIn("Commit locally", reason)
        self.assertIn("reword", reason)

    def test_a_push_or_a_write_is_refused_in_the_code_of_a_repl_call(self):
        home, _, side = bounded_tree(self)
        for code in REFUSED_CODE:
            with self.subTest(code=code):
                result = run_program(home, stdin=tool_call(side, "REPL", {"code": code}))
                self.assertEqual(decision(result), "deny")

    def test_the_code_of_a_repl_call_that_only_reads_passes(self):
        home, _, side = bounded_tree(self)
        for code in ALLOWED_CODE:
            with self.subTest(code=code):
                result = run_program(home, stdin=tool_call(side, "REPL", {"code": code}))
                self.assertEqual(result.stdout, "")

    def test_the_reason_for_a_refused_program_says_how_to_read_and_to_reword(self):
        home, _, side = bounded_tree(self)
        result = run_program(home, stdin=shell_call(side, "gh pr create"))
        reason = json.loads(result.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("context-central fetch", reason)
        self.assertIn("reword", reason)
        self.assertIn("Commit locally", reason)

    def test_a_long_run_of_options_with_no_push_is_read_without_delay(self):
        home, _, side = bounded_tree(self)
        result = run_program(home, stdin=shell_call(side, "git " + "-C -C " * 60 + "status"))
        self.assertEqual(result.stdout, "")

    def test_a_call_whose_input_is_no_object_is_refused_in_a_bounded_tree(self):
        home, _, side = bounded_tree(self)
        result = run_program(home, stdin=tool_call(side, "Bash", "git status"))
        self.assertEqual(result.returncode, 0)
        self.assertEqual(decision(result), "deny")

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

    def test_a_session_start_in_a_bounded_tree_is_given_the_standing_text(self):
        home, _, side = bounded_tree(self)
        result = run_program(home, stdin=session_start(side))
        answer = json.loads(result.stdout)["hookSpecificOutput"]
        self.assertEqual(answer["hookEventName"], "SessionStart")
        self.assertEqual(answer["additionalContext"], STANDING_TEXT)


class UnboundedSession(unittest.TestCase):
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
