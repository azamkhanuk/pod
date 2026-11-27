import argparse
import json
import os
import re
import shlex
import shutil
import sys
import tempfile
from datetime import date

MARKER_NAME = "pod-bounds.md"
HOOK_COMMAND = '/usr/bin/python3 -I "$HOME/.claude/hooks/pod-bounds.py"'
HOOK_MATCHERS = {
    "PreToolUse": "Bash|Monitor|REPL|mcp__.*",
    "SessionStart": "startup|resume|clear|compact",
}
SCANNED_FIELDS = ("command", "code")

OPTION_VALUE = r"""(?:"[^"]*"|'[^']*'|\S+)"""
GIT_PUSH = re.compile(
    r"\bgit\b(?:\s+(?:(?:-[Cc]|--git-dir|--work-tree|--namespace)\s+"
    + OPTION_VALUE
    + r"|--?[\w-]+(?:=\S+)?))*\s+(?:push|send-pack)\b"
)
PROGRAM_CALL = re.compile(r"(?<![\w.-])(gh|acli|az)(?![\w./-])([^;&|\n()`]*)")
SUBCOMMAND_WORD = re.compile(r"^[a-z][a-z0-9-]*$")
WRITING_TOOL = re.compile(r"^(?:create|add|edit|update|transition|merge|delete)(?![a-z])")

HELP_WORDS = {"--version", "--help", "-h", "help", "version"}
GH_GROUPS = {"pr", "issue", "repo", "run", "release", "workflow", "label"}
GH_READS = {"view", "list", "status", "diff", "checks"}
GH_API_FIELDS = {"-f", "-F", "--field", "--raw-field", "--input"}
GH_API_FIELD_PREFIXES = ("--field=", "--raw-field=", "--input=")
READ_VERBS = {"view", "show", "list", "search", "query"}

ADVICE = (
    "Refused by the bounds of this pod run ({marker}): {why}. "
    'The owner\'s words: "it strictly should not, include making any Jira comments or pushing the code. '
    'It should only make the local commits". '
    "Commit locally, as the git identity the repository resolves, and stop there. "
    "Look for no other way to do this: tell your coordinator what was refused."
)


def linked_git_folder(folder, dot_git):
    try:
        with open(dot_git, encoding="utf-8") as handle:
            first = handle.readline().strip()
    except OSError:
        return None
    if not first.startswith("gitdir:"):
        return None
    return os.path.normpath(os.path.join(folder, first[len("gitdir:"):].strip()))


def git_folder_at(folder):
    dot_git = os.path.join(folder, ".git")
    if os.path.isdir(dot_git):
        return dot_git
    if os.path.isfile(dot_git):
        return linked_git_folder(folder, dot_git)
    return None


def git_folder_above(start):
    folder = os.path.abspath(start)
    while True:
        found = git_folder_at(folder)
        if found or os.path.lexists(os.path.join(folder, ".git")):
            return found
        parent = os.path.dirname(folder)
        if parent == folder:
            return None
        folder = parent


def marker_in_force(folders):
    for folder in folders:
        if not folder:
            continue
        git_folder = git_folder_above(folder)
        if git_folder and os.path.isfile(os.path.join(git_folder, MARKER_NAME)):
            return os.path.join(git_folder, MARKER_NAME)
    return None


def tokens_of(text):
    try:
        return shlex.split(text)
    except ValueError:
        return [part.strip("\"'") for part in text.split()]


def gh_api_reads(tokens):
    for index, token in enumerate(tokens):
        if token in ("-X", "--method"):
            if tokens[index + 1 : index + 2] not in (["GET"], ["get"]):
                return False
        elif token.startswith("--method="):
            if token.split("=", 1)[1].upper() != "GET":
                return False
        elif token.startswith("-X") and token[2:].upper() != "GET":
            return False
        elif token in GH_API_FIELDS or token.startswith(GH_API_FIELD_PREFIXES):
            return False
        elif re.match(r"^-[fF].", token):
            return False
    return True


def known_read(program, tokens):
    if not tokens or tokens[0] in HELP_WORDS:
        return True
    if program == "gh":
        if tokens[0] == "api":
            return gh_api_reads(tokens[1:])
        if tokens[0] == "search":
            return True
        if tokens[0] == "auth":
            return tokens[1:2] == ["status"]
        return tokens[0] in GH_GROUPS and tokens[1:2] != [] and tokens[1] in GH_READS
    words = []
    for token in tokens:
        if not SUBCOMMAND_WORD.match(token):
            break
        words.append(token)
    return bool(words) and words[-1] in READ_VERBS


def refusal_of_text(text):
    if GIT_PUSH.search(text):
        return "a push does not leave this machine in a pod run, and a push named inside another command is refused too, so reword it"
    for match in PROGRAM_CALL.finditer(text):
        program = match.group(1)
        if not known_read(program, tokens_of(match.group(2))):
            return (
                "a call of `" + program + "` is let through only where it is a known read, "
                "and a ticket or a pull request is read with `context-central fetch`"
            )
    return None


def tool_writes(tool):
    last = tool.rsplit("__", 1)[-1]
    return bool(WRITING_TOOL.match(last[:1].lower() + last[1:]))


def deny(marker, why):
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": ADVICE.format(marker=marker, why=why),
                }
            }
        )
    )


def read_payload(raw):
    try:
        payload = json.loads(raw)
    except ValueError:
        return None
    return payload if isinstance(payload, dict) else None


def answer_hook(raw):
    payload = read_payload(raw)
    working_folder = payload.get("cwd") if payload else os.getcwd()
    marker = marker_in_force([os.environ.get("CLAUDE_PROJECT_DIR"), working_folder])
    if not marker:
        return 0
    if payload is None:
        deny(marker, "the hook could not read the tool call, so it fails closed")
        return 0
    event = payload.get("hook_event_name")
    if event == "SessionStart":
        with open(marker, encoding="utf-8") as handle:
            text = handle.read()
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}))
        return 0
    if event != "PreToolUse":
        return 0
    tool = payload.get("tool_name") or ""
    tool_input = payload.get("tool_input") or {}
    if tool.startswith("mcp__"):
        if tool_writes(tool):
            deny(marker, "a tool of a server that writes is not used in a pod run")
        return 0
    for field in SCANNED_FIELDS:
        text = tool_input.get(field) if isinstance(tool_input, dict) else None
        if isinstance(text, str):
            why = refusal_of_text(text)
            if why:
                deny(marker, why)
                return 0
    return 0


def fail(message):
    print("pod-bounds: " + message, file=sys.stderr)
    return 1


def load_settings(path):
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("not a JSON object")
    return data


def is_ours(hook):
    return isinstance(hook, dict) and "pod-bounds.py" in str(hook.get("command", ""))


def holds_entries(data):
    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        return False
    for event, matcher in HOOK_MATCHERS.items():
        entries = hooks.get(event)
        if not isinstance(entries, list):
            return False
        wanted = {"matcher": matcher, "hooks": [{"type": "command", "command": HOOK_COMMAND}]}
        if wanted not in entries:
            return False
        if sum(1 for entry in entries for hook in entry.get("hooks", []) if is_ours(hook)) != 1:
            return False
    return True


def file_holds_entries(path):
    try:
        return holds_entries(load_settings(path))
    except (OSError, ValueError):
        return False


def write_settings(path, data):
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=folder, prefix=".settings-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        if os.path.exists(path):
            shutil.copymode(path, temporary)
        os.replace(temporary, path)
    except BaseException:
        if os.path.exists(temporary):
            os.remove(temporary)
        raise


def add_entries(path):
    try:
        data = load_settings(path)
    except (OSError, ValueError) as problem:
        return fail(path + " is left as it is, since it could not be read as settings: " + str(problem))
    if holds_entries(data):
        print("ok hook entries in " + path)
        return 0
    hooks = data.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        return fail(path + " is left as it is, since its hooks are not an object")
    for event, matcher in HOOK_MATCHERS.items():
        kept = []
        for entry in hooks.get(event) or []:
            if isinstance(entry, dict) and any(is_ours(hook) for hook in entry.get("hooks", [])):
                others = [hook for hook in entry["hooks"] if not is_ours(hook)]
                if others:
                    kept.append(dict(entry, hooks=others))
            else:
                kept.append(entry)
        kept.append({"matcher": matcher, "hooks": [{"type": "command", "command": HOOK_COMMAND}]})
        hooks[event] = kept
    copy = path + ".bak-" + date.today().isoformat() + "-pod"
    if os.path.exists(path) and not os.path.exists(copy):
        shutil.copy2(path, copy)
    write_settings(path, data)
    print("made hook entries in " + path)
    return 0


def check_entries(path):
    if file_holds_entries(path):
        print("ok hook entries in " + path)
        return 0
    print("missing hook entries in " + path)
    return 1


def settings_in_force():
    files = [os.path.join(os.path.expanduser("~"), ".claude", "settings.json")]
    other = os.environ.get("CLAUDE_CONFIG_DIR")
    if other and os.path.abspath(os.path.join(other, "settings.json")) != os.path.abspath(files[0]):
        files.append(os.path.join(other, "settings.json"))
    return files


def marker_for_tree(folder):
    git_folder = git_folder_at(os.path.abspath(folder))
    if not git_folder or not os.path.isdir(git_folder):
        return None
    return os.path.join(git_folder, MARKER_NAME)


def set_marker(folder, text_file):
    marker = marker_for_tree(folder)
    if not marker:
        return fail(folder + " is no git work tree, so nothing was set")
    try:
        with open(text_file, encoding="utf-8") as handle:
            text = handle.read()
    except OSError as problem:
        return fail("the text could not be read: " + str(problem))
    if not text.strip():
        return fail(text_file + " holds no words, so nothing was set")
    for path in settings_in_force():
        if not file_holds_entries(path):
            return fail(
                "the guard is not installed in " + path + ", so the bounds would not hold and nothing was set: "
                "run install.sh of the pod repository, with --config-dir for a second settings folder"
            )
    with open(marker, "w", encoding="utf-8") as handle:
        handle.write(text)
    print(marker)
    return 0


def show_marker(folder):
    marker = marker_for_tree(folder)
    if marker and os.path.isfile(marker):
        print("bounded " + marker)
        return 0
    print("not bounded")
    return 1


def clear_marker(folder):
    marker = marker_for_tree(folder)
    if marker and os.path.isfile(marker):
        os.remove(marker)
    return 0


def run_command(arguments):
    parser = argparse.ArgumentParser(prog="pod-bounds.py")
    commands = parser.add_subparsers(dest="command", required=True)
    setter = commands.add_parser("set")
    setter.add_argument("--worktree", required=True)
    setter.add_argument("--text-file", required=True)
    for name in ("show", "clear"):
        commands.add_parser(name).add_argument("--worktree", required=True)
    entry = commands.add_parser("hook-entry")
    entry.add_argument("action", choices=("add", "check"))
    entry.add_argument("--settings", required=True)
    chosen = parser.parse_args(arguments)
    if chosen.command == "set":
        return set_marker(chosen.worktree, chosen.text_file)
    if chosen.command == "show":
        return show_marker(chosen.worktree)
    if chosen.command == "clear":
        return clear_marker(chosen.worktree)
    if chosen.action == "add":
        return add_entries(chosen.settings)
    return check_entries(chosen.settings)


def main():
    if len(sys.argv) > 1:
        return run_command(sys.argv[1:])
    return answer_hook(sys.stdin.read())


sys.exit(main())
