import argparse
import json
import os
import re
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
NESTING_LIMIT = 4

LITERAL_PUSH = re.compile(r"\bgit[ \t]+(?:push|send-pack)\b")
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
SUBCOMMAND_WORD = re.compile(r"^[a-z][a-z0-9-]*$")
NAME_WORDS = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")
LIST_MARKS = str.maketrans({"[": " ", "]": " ", ",": " "})

WATCHED_PROGRAMS = {"git", "gh", "acli", "az"}
SHELL_KEYWORDS = {"then", "do", "else", "elif", "if", "while", "until", "!", "{", "}", "time"}
WRAPPERS = {"sudo", "env", "command", "exec", "nohup", "nice", "xargs", "noglob", "builtin", "stdbuf", "timeout"}
GIT_VALUE_OPTIONS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"}

HELP_WORDS = {"--version", "--help", "-h", "help", "version"}
GH_GROUPS = {"pr", "issue", "repo", "run", "release", "workflow", "label"}
GH_READS = {"view", "list", "status", "diff", "checks"}
GH_API_VALUE_FLAGS = {"-H", "--header", "-q", "--jq", "-t", "--template", "-p", "--preview", "--cache", "--hostname"}
GH_API_PLAIN_FLAGS = {"-i", "--include", "--paginate", "--slurp", "--silent", "--verbose"}
READ_VERBS = {"view", "show", "list", "search", "query"}
WRITING_WORDS = {"create", "add", "edit", "update", "transition", "merge", "delete", "push"}

PUSH_REFUSED = (
    "a push does not leave this machine in a pod run, and a push named inside another command is refused too, "
    "so reword a command that only names one, or give a commit its message in a file"
)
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


def substitution_bodies(text):
    bodies = []
    index = 0
    while True:
        start = text.find("$(", index)
        if start < 0:
            break
        depth, end = 1, start + 2
        while end < len(text) and depth:
            depth += {"(": 1, ")": -1}.get(text[end], 0)
            end += 1
        bodies.append(text[start + 2 : end - 1 if depth == 0 else end])
        index = end
    ticks = text.split("`")
    bodies.extend(ticks[1::2])
    return bodies


def commands_in(text):
    found, quoted = [], []
    stack = []
    words, word = [], None
    index, length = 0, len(text)

    def add(piece):
        nonlocal word
        if word is None:
            word = []
        word.append(piece)

    def close_word():
        nonlocal word
        if word is not None:
            words.append("".join(word))
            word = None

    def close_command():
        nonlocal words
        close_word()
        if words:
            found.append(words)
        words = []

    while index < length:
        char = text[index]
        following = text[index + 1] if index + 1 < length else ""
        if char == "\\":
            if following != "\n":
                add(following)
            index += 2
        elif char == "'":
            end = text.find("'", index + 1)
            end = length if end < 0 else end
            add(text[index + 1 : end])
            quoted.append(text[index + 1 : end])
            index = end + 1
        elif char == '"':
            end, inner = index + 1, []
            while end < length and text[end] != '"':
                if text[end] == "\\" and end + 1 < length:
                    inner.append(text[end + 1])
                    end += 2
                else:
                    inner.append(text[end])
                    end += 1
            body = "".join(inner)
            add(body)
            quoted.append(body)
            index = end + 1
        elif char == "(" or (char == "$" and following == "("):
            if char == "$":
                add("$")
                index += 1
            stack.append((words, word, ")"))
            words, word = [], None
            index += 1
        elif char == ")":
            close_command()
            if stack and stack[-1][2] == ")":
                words, word, _ = stack.pop()
            index += 1
        elif char == "`":
            if stack and stack[-1][2] == "`":
                close_command()
                words, word, _ = stack.pop()
            else:
                stack.append((words, word, "`"))
                words, word = [], None
            index += 1
        elif char in " \t":
            close_word()
            index += 1
        elif char in ";&|\n":
            close_command()
            index += 1
        else:
            add(char)
            index += 1
    close_command()
    while stack:
        words, word, _ = stack.pop()
        close_command()
    return found, quoted


def call_of(words):
    index, wrapped = 0, False
    while index < len(words):
        word = words[index]
        if ASSIGNMENT.match(word) or word in SHELL_KEYWORDS:
            index += 1
        elif os.path.basename(word) in WRAPPERS:
            wrapped = True
            index += 1
        elif wrapped and word.startswith("-"):
            index += 1
        else:
            break
    if wrapped:
        for later in range(index, len(words)):
            if os.path.basename(words[later]) in WATCHED_PROGRAMS:
                index = later
                break
    if index >= len(words):
        return None, []
    return os.path.basename(words[index]), words[index + 1 :]


def git_pushes(arguments):
    index = 0
    while index < len(arguments):
        if arguments[index] in GIT_VALUE_OPTIONS:
            index += 2
        elif arguments[index].startswith("-"):
            index += 1
        else:
            break
    if arguments[index : index + 1] == ["stash"]:
        return False
    return any(argument in ("push", "send-pack") for argument in arguments)


def gh_api_reads(arguments):
    index = 0
    while index < len(arguments):
        word = arguments[index]
        name, _, value = word.partition("=")
        if word in ("-X", "--method"):
            if arguments[index + 1 : index + 2] not in (["GET"], ["get"]):
                return False
            index += 2
            continue
        if name == "--method":
            if value.upper() != "GET":
                return False
        elif word.startswith("-X"):
            if word[2:].upper() != "GET":
                return False
        elif word in GH_API_VALUE_FLAGS:
            index += 2
            continue
        elif name not in GH_API_VALUE_FLAGS and word not in GH_API_PLAIN_FLAGS and word.startswith("-"):
            return False
        index += 1
    return True


def known_read(program, arguments):
    if not arguments or arguments[0] in HELP_WORDS:
        return True
    if program == "gh":
        if arguments[0] == "api":
            return gh_api_reads(arguments[1:])
        if arguments[0] == "search":
            return True
        if arguments[0] == "auth":
            return arguments[1:2] == ["status"]
        return arguments[0] in GH_GROUPS and arguments[1:2] != [] and arguments[1] in GH_READS
    words = []
    for argument in arguments:
        if not SUBCOMMAND_WORD.match(argument):
            break
        words.append(argument)
    return bool(words) and words[-1] in READ_VERBS


def refusal_of_commands(text, depth):
    commands, quoted = commands_in(text.translate(LIST_MARKS))
    for words in commands:
        program, arguments = call_of(words)
        if program == "git" and git_pushes(arguments):
            return PUSH_REFUSED
        if program in ("gh", "acli", "az") and not known_read(program, arguments):
            return (
                "a call of `" + program + "` is let through only where it is a known read: "
                "read a ticket or a pull request with `context-central fetch`, "
                "and reword a command that only names the program"
            )
    if depth < NESTING_LIMIT:
        for body in quoted:
            nested = [body] if any(mark in body for mark in " \t\n;&|") else []
            for inner in nested + substitution_bodies(body):
                why = refusal_of_commands(inner, depth + 1)
                if why:
                    return why
    return None


def refusal_of_text(text):
    if LITERAL_PUSH.search(text):
        return PUSH_REFUSED
    return refusal_of_commands(text, 0)


def tool_writes(tool):
    words = NAME_WORDS.findall(tool.rsplit("__", 1)[-1])
    return bool(words) and words[0].lower() in WRITING_WORDS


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


def refusal_of_call(payload):
    tool = payload.get("tool_name") or ""
    tool_input = payload.get("tool_input")
    if tool.startswith("mcp__"):
        return "a tool of a server that writes is not used in a pod run" if tool_writes(tool) else None
    for field in SCANNED_FIELDS:
        text = tool_input.get(field)
        if isinstance(text, str):
            why = refusal_of_text(text)
            if why:
                return why
    return None


def answer_hook(raw):
    payload = read_payload(raw)
    try:
        working_folder = payload.get("cwd") if payload else os.getcwd()
        marker = marker_in_force([os.environ.get("CLAUDE_PROJECT_DIR"), working_folder])
    except (OSError, TypeError, ValueError):
        return 0
    if not marker:
        return 0
    if payload is None:
        deny(marker, "the hook could not read the tool call, so it fails closed")
        return 0
    event = payload.get("hook_event_name")
    if event == "SessionStart":
        try:
            with open(marker, encoding="utf-8") as handle:
                text = handle.read()
        except OSError:
            return 0
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}))
        return 0
    if event != "PreToolUse":
        return 0
    try:
        why = refusal_of_call(payload)
    except Exception:
        why = "the guard failed on this call, so it fails closed"
    if why:
        deny(marker, why)
    return 0


def fail(message):
    print("pod-bounds: " + message, file=sys.stderr)
    return 1


def read_settings(path):
    if not os.path.exists(path):
        return None, {}
    with open(path, "rb") as handle:
        raw = handle.read()
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("not a JSON object")
    return raw, data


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
        ours = [hook for entry in entries if isinstance(entry, dict) for hook in entry.get("hooks") or [] if is_ours(hook)]
        if len(ours) != 1:
            return False
    return True


def file_holds_entries(path):
    try:
        return holds_entries(read_settings(path)[1])
    except (OSError, ValueError):
        return False


def write_settings(path, was, data):
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=folder, prefix=".settings-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        if was is not None:
            shutil.copymode(path, temporary)
            with open(path, "rb") as now:
                if now.read() != was:
                    raise RuntimeError("it changed while it was being read")
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.remove(temporary)


def add_entries(given):
    path = os.path.realpath(given)
    try:
        was, data = read_settings(path)
    except (OSError, ValueError) as problem:
        return fail(path + " is left as it is, since it could not be read as settings: " + str(problem))
    if holds_entries(data):
        print("ok hook entries in " + given)
        return 0
    hooks = data.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        return fail(path + " is left as it is, since its hooks are not an object")
    for event, matcher in HOOK_MATCHERS.items():
        kept = []
        for entry in hooks.get(event) or []:
            if isinstance(entry, dict) and any(is_ours(hook) for hook in entry.get("hooks") or []):
                others = [hook for hook in entry["hooks"] if not is_ours(hook)]
                if others:
                    kept.append(dict(entry, hooks=others))
            else:
                kept.append(entry)
        kept.append({"matcher": matcher, "hooks": [{"type": "command", "command": HOOK_COMMAND}]})
        hooks[event] = kept
    copy = path + ".bak-" + date.today().isoformat() + "-pod"
    if was is not None and not os.path.exists(copy):
        shutil.copy2(path, copy)
    try:
        write_settings(path, was, data)
    except (OSError, RuntimeError) as problem:
        return fail(path + " is left as it is: " + str(problem) + ". Run it again.")
    print("made hook entries in " + given)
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
    if os.path.isdir(os.path.join(os.path.abspath(folder), ".git")):
        return fail(folder + " is a main checkout and not a work tree of its own, so nothing was set")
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
