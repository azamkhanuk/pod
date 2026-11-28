import json
import shutil
import subprocess
import unittest

from helpers import (
    STANDING_TEXT,
    bounded_tree,
    decision,
    environment,
    make_work_tree,
    run_program,
    run_program_in_a_removed_folder,
    scratch,
    session_start,
    shell_call,
    tool_call,
)

GH = shutil.which("gh")
ALWAYS_A_READ = ("search", "status")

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
    "eval gh pr create --fill",
    "eval git -C . push",
    "f() { gh pr create --fill; }; f",
    "f() { git -C . push; }; f",
    "function f { gh pr create; }; f",
    "time -p gh pr create",
    "find . -maxdepth 2 -name .git -execdir git -C . push \\;",
    "caffeinate -i gh pr create --fill",
    "ssh host git -C /r push",
    "2>/dev/null gh pr create",
    "coproc gh pr create",
    "echo gh pr create | sh",
    "$(command -v gh) pr create",
    "$(command -v git) -C . push",
    "git -C . push>/dev/null",
    "git -C . push>out.log 2>&1",
    "git -C . push< /dev/null",
    "Git -C . push",
    "GIT -C . push origin work",
    "Gh pr create --fill",
    "git -C . send-pack origin",
    "sh -c 'gh pr create --fill'",
    "FOO=1 gh pr create",
    "python3 - <<'EOF'\nimport subprocess\nsubprocess.check_call(\n    [\"gh\",\n     \"pr\",\n     \"create\"])\nEOF",
    "gh pr -R o/r create --fill",
    "gh -R o/r pr create --fill",
    "gh --repo o/r issue comment 3 --body x",
    "gh -R o/r api -X POST repos/o/r/issues",
    "gh pr -R o/r",
    "acli jira --site x workitem create",
    "acli jira workitem --verbose create",
    "az repos --debug pr create",
    "az --debug repos pr create",
    "gh " + "-R o/r " * 40 + "pr create --fill",
    'out="$(git -C "$tree" push origin work 2>&1)"',
    'echo "$(gh api "repos/o/r/issues/5/comments" -f body=done)"',
    'echo "$(echo "$(git -C "$tree" push)")"',
    'out="`git -C "$tree" push origin work`"',
    'echo "a $(echo ")") b" && git -C . push',
    '"$(command -v gh)" pr create',
    "`command -v gh` pr create",
    '"`command -v gh`" pr create',
    '"$(which gh)" pr create --fill',
    "`which gh` pr create",
    '"$(type -P gh)" pr create',
    "`type -p gh` pr create",
    '"$(command -v gh 2>/dev/null)" pr create',
    "$(command -v gh 2>/dev/null) pr create",
    "$(command -v gh 2>&1) pr create",
    "`which gh 2> /dev/null` issue comment 3 -b x",
    '"$(command -v git)" -C . push',
    "`command -v git` -C . push origin work",
    '"$(command -v acli)" jira workitem create',
    "git --git-dir /r/.git push",
    "git --work-tree /r push",
    "git --namespace n push",
    "git --exec-path /x push",
    "git --config-env http.extraheader=VAR push",
    "gh my-extension create x",
    "FOO=1 BAR=2 gh my-extension create x",
    "(gh my-extension create x)",
    "$(gh my-extension create x)",
    'echo "$(gh my-extension create x)"',
    "npm test && gh my-extension create x",
    "gh my-extension",
    "gh my-extension --flag list",
    "gh -R o/r my-extension create x",
    "gh help pr",
    "gh version",
    "/opt/homebrew/bin/gh my-extension create x",
    "az group delete --name x",
    "az login",
    "acli feedback create",
    "if (gh my-extension create x); then :; fi",
    "diff <(gh my-extension create x) notes.txt",
    "2>/dev/null gh my-extension create x",
    ">/dev/null 2>&1 gh my-extension create x",
    "FOO=1 2>/dev/null gh my-extension create x",
    "a=(1 2); gh my-extension create x",
    "f() { :; }; gh my-extension create x",
    "> `mktemp` gh my-extension create x",
    ">|out gh my-extension create x",
    "gh 2>/dev/null pr create --fill",
    "gh pr 2>/dev/null create --fill",
    "git 2>/dev/null -C . push",
    "git >out push origin work",
    'gh "$@" pr create --fill',
    "gh $@ my-extension create x",
    "sudo gh discussion create",
    "sudo gh skill install o/r",
    "sudo gh agent-task create x",
    "sudo gh completion -s zsh",
    "sudo gh licenses add x",
    "sudo gh preview run x",
    "gh pr &>/dev/null create --fill",
    "gh api repos/o/r/issues/3/comments &>/dev/null -f body=x",
    "git &>/dev/null push --no-verify",
    "git &>>out.log -C . push",
    "gh pr >&| out create --fill",
    "git >&|out -C . push",
    "git >! out -C . push --no-verify",
    "git >>! out -C . push",
    "git >&! out -C . push",
    "git &>! out -C . push",
    "git &>| out -C . push",
    "git >! -C . push --no-verify",
    "x &>out gh my-extension create y",
    "$(command -v gh 2>! /dev/null) pr create",
    '"$(command -v gh 2>! /dev/null)" pr create',
    "gh $@= my-extension create x",
    "gh =$@ my-extension create x",
]

REFUSED_CODE = [
    'spawnSync("git", ["push"])',
    'subprocess.run(["git", "push"])',
    "await $`git -C ${dir} push`",
    'execFileSync("gh", ["pr", "create", "--fill"])',
    "import subprocess; subprocess.run('git push', shell=True)",
    'spawnSync("git", [\n  "push",\n  "origin",\n  branch,\n])',
    'spawnSync(\n  "git",\n  ["push", "origin", branch],\n)',
    'subprocess.run(["git", "-C", tree,\n  "push", "origin"])',
    'execFileSync("gh", [\n  "pr",\n  "create",\n  "--fill",\n])',
    "await $`gh my-extension create x`",
]

ALLOWED_CODE = [
    "const r = await $`gh pr view 5`; console.log(r.stdout)",
    'const out = await $`git status --short`; ({out, note: "nothing pushed"})',
    'console.log("gh is optional")',
    'print("gh", "acli")',
    'console.log("gh", "is", "optional")',
    'gh = shutil.which("gh")',
    "const [gh, az] = tools",
    "const run = (gh, az) => gh.version(az)",
    'subprocess.run(["gh", "my-extension", "list"])',
    'console.log("$(" + name + ")")',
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
    "timeout 60 rg -n gh lib",
    "env LC_ALL=C grep -rn gh lib",
    "command grep -rn az docs",
    "xargs grep -l gh < files",
    "sudo ls /opt/gh /opt/az",
    "command -v gh acli az",
    'git commit -m "fix: a thing" -m "gh is optional now"',
    'rg -n "gh pr" skills',
    "rg -n 'acli jira' skills",
    "git grep -n push",
    'git grep -n "push" -- lib',
    "git log --grep push --oneline",
    "git log -S push",
    "git checkout push",
    "git add push",
    "git help push",
    "gh pr",
    "az boards",
    "gh pr -R o/r view 5",
    "gh -R o/r pr list",
    "gh --repo o/r issue view 3 --comments",
    "az repos --debug pr list",
    "acli jira --site x workitem view K-1",
    "rg -n gh -e pattern lib",
    'echo "$(git -C "$tree" status --short)"',
    'title="$(gh pr view "$number" --json title)"',
    'echo "an open $( in a sentence" && git -C . status',
    '"$(command -v gh)" pr view 5',
    "`command -v gh 2>/dev/null` pr list",
    'echo "$(command -v gh acli az)"',
    '"$(command -v git)" -C . status',
    'ls "$(command -v gh)"',
    'gh api --header "Accept: text/plain" repos/o/r/pulls',
    "gh api -q -1 repos/o/r/pulls",
    "gh api -t -x repos/o/r/pulls",
    "gh api --template -x repos/o/r/pulls",
    "gh api -p -corsair repos/o/r/pulls",
    "gh api --preview -corsair repos/o/r/pulls",
    "gh api --cache -1 repos/o/r/pulls",
    "gh api --hostname -ghe.example.com repos/o/r/pulls",
    "gh api -i repos/o/r/pulls",
    "gh api --include repos/o/r/pulls",
    "gh api --slurp repos/o/r/pulls",
    "gh api --silent repos/o/r/pulls",
    "gh api --verbose repos/o/r/pulls",
    "gh",
    "gh --help",
    "gh my-extension list",
    "gh -R o/r my-extension view 5",
    "FOO=1 gh my-extension list --json name",
    "az --version",
    "az account show",
    "acli feedback list",
    "gh discussion list",
    "sudo gh skill view x",
    "sudo gh my-extension create x",
    'eval "gh my-extension create x"',
    "if true; then gh my-extension create x; fi",
    "echo gh my-extension create x",
    'git commit -m "gh my-extension create is how a thing is made"',
    "gh status --org x",
    "tools=(gh acli az)",
    "for tool in gh acli az; do command -v $tool; done",
    "python3 - <<'EOF'\nimport shutil\ngh = shutil.which(\"gh\")\nprint(\"gh\", \"acli\", gh)\nEOF",
    "node -e 'console.log(\"gh\", \"is\", \"optional\")'",
    "2>/dev/null gh my-extension list",
    "gh --version 2>/dev/null",
    "gh --version 2>&1 | head -1",
    "gh --help 2>&1 | head",
    "az --version 2>/dev/null",
    "gh > out.txt",
    "x=$(gh --version 2>/dev/null)",
    "gh pr list 2>/dev/null",
    "gh 2>/dev/null pr view 5",
    "gh api repos/o/r/pulls > pulls.json",
    "> `mktemp` gh my-extension list",
    "gh pr view 5 &>/dev/null",
    "gh --version &>/dev/null",
    "command -v gh &>/dev/null && gh pr list",
    "git status &>> build.log",
    "npm test &>gh.log",
    "gh pr list >! out.txt",
    "gh pr list >&| out.txt",
    "gh my-extension list &>/dev/null",
    "gh pr list < /dev/null &>out.txt",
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
    "mcp__github__issue_write",
    "mcp__github__pullRequestReviewWrite",
    "mcp__linear__save_issue",
    "mcp__tracker__SAVE_ISSUE",
    "mcp__slack__send_message",
    "mcp__forum__post_message",
    "mcp__github__comment_on_issue",
    "mcp__github__submit_review",
    "mcp__forum__replyToThread",
]

ALLOWED_TOOLS = [
    "mcp__atlassian__getJiraIssue",
    "mcp__atlassian__searchJiraIssuesUsingJql",
    "mcp__github__get_pull_request",
    "mcp__github__list_issues",
    "mcp__places__address_lookup",
    "mcp__github__updates_feed",
    "mcp__github__get_issue_comments",
    "mcp__forum__list_posts",
    "mcp__mail__search_sent",
    "mcp__docs__read_writeup",
    "mcp__forum__get_replies",
]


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
