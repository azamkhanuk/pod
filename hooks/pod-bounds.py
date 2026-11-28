import argparse
import json
import os
import re
import shutil
import sys
import tempfile
from datetime import date

MARKER_NAME = "pod-bounds.md"
HOOKS_FOLDER = "pod-hooks"
HOOKS_CONFIG = "pod-bounds.gitconfig"
OWN_INCLUDES = r"^includeif\.gitdir:\./.+\.path$"
PUSH_HOOK = "pre-push"
GIT_HOOK_NAMES = (
    "applypatch-msg", "pre-applypatch", "post-applypatch", "pre-commit", "pre-merge-commit", "prepare-commit-msg",
    "commit-msg", "post-commit", "pre-rebase", "post-checkout", "post-merge", "pre-push", "pre-receive", "update",
    "proc-receive", "post-receive", "post-update", "reference-transaction", "push-to-checkout", "pre-auto-gc",
    "post-rewrite", "sendemail-validate", "fsmonitor-watchman", "p4-changelist", "p4-prepare-changelist",
    "p4-post-changelist", "p4-pre-submit", "post-index-change",
)
PASS_THROUGH = """#!/bin/sh
own={own}
folder=
while IFS= read -r path; do
  [ "$path" = "$own" ] || folder=$path
done <<POD
$(git config --type=path --get-all core.hooksPath)
POD
[ -n "$folder" ] || folder=$(git rev-parse --git-common-dir)/hooks
hook=$folder/${{0##*/}}
[ -f "$hook" ] && [ -x "$hook" ] || exit 0
exec "$hook" "$@"
"""
HOOK_COMMAND = '/usr/bin/python3 -I "$HOME/.claude/hooks/pod-bounds.py"'
HOOK_MATCHERS = {
    "PreToolUse": "Bash|Monitor|REPL|mcp__.*",
    "SessionStart": "startup|resume|clear|compact",
}
SCANNED_FIELDS = ("command", "code")
NESTING_LIMIT = 4
OPEN_SUBSTITUTIONS_FOLLOWED = 4
OPTIONS_PASSED_OVER = 16
SUBCOMMANDS_READ = 12

LITERAL_PUSH = re.compile(r"\bgit[ \t]+(?:push|send-pack)\b", re.IGNORECASE)
SUBCOMMAND_WORD = re.compile(r"^[a-z][a-z0-9-]*$")
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\+?=")
NAME_WORDS = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")
LIST_MARKS = str.maketrans({"[": " ", "]": " ", ",": " "})

GIT_VALUE_OPTIONS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"}
PROGRAM_GROUPS = {
    "gh": {
        "agent-task", "alias", "api", "attestation", "auth", "browse", "cache", "codespace", "completion", "config",
        "copilot", "discussion", "extension", "gist", "gpg-key", "issue", "label", "licenses", "org", "pr", "preview",
        "project", "release", "repo", "ruleset", "run", "search", "secret", "skill", "ssh-key", "status", "variable",
        "workflow",
    },
    "acli": {"admin", "auth", "confluence", "jira", "rovodev"},
    "az": {"artifacts", "boards", "devops", "pipelines", "repos"},
}
GH_READS = {"view", "list", "status", "diff", "checks"}
GH_API_VALUE_FLAGS = {"-H", "--header", "-q", "--jq", "-t", "--template", "-p", "--preview", "--cache", "--hostname"}
GH_API_PLAIN_FLAGS = {"-i", "--include", "--paginate", "--slurp", "--silent", "--verbose"}
READ_VERBS = {"view", "show", "list", "search", "query"}
WRITING_WORDS = {
    "create", "add", "edit", "update", "transition", "merge", "delete", "push",
    "save", "send", "post", "comment", "submit", "reply",
}
LOCATORS = (["command", "-v"], ["which"], ["type", "-P"], ["type", "-p"])

PUSH_REFUSED = (
    "a push does not leave this machine in a pod run, and a push named inside another command is refused too, "
    "so reword a command that only names one, or give a commit its message in a file"
)
ADVICE = (
    "Refused by the bounds of this pod run ({marker}): {why}. "
    'The owner\'s words: "it strictly should not, include making any Jira comments or pushing the code. '
    'It should only make the local commits". '
    "Commit locally, as the git identity the repository resolves, and stop there. "
    "Where this was a write or a push, look for no other way to do it: tell your coordinator what was refused."
)
PUSH_HOOK_WHY = "a push does not leave this machine in a pod run, and here git itself refuses one"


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


class Command(list):
    redirected = None


def located_program(command):
    plain = command[: command.redirected]
    for locator in LOCATORS:
        if plain[: len(locator)] == locator and len(plain) == len(locator) + 1:
            return plain[-1]
    return None


def located_in(quoted):
    if quoted.startswith("$(") and quoted.endswith(")"):
        body = quoted[2:-1]
    elif len(quoted) > 1 and quoted[0] == quoted[-1] == "`":
        body = quoted[1:-1]
    else:
        return None
    found, _ = commands_in(body, locate=False)
    return located_program(found[0]) if len(found) == 1 else None


def quote_end(text, index):
    while index < len(text) and text[index] != '"':
        if text[index] == "\\":
            index += 2
        elif text[index] == "`" or text.startswith("$(", index):
            index = substitution_end(text, index)
            if index is None:
                return None
        else:
            index += 1
    return index + 1 if index < len(text) else None


def substitution_end(text, index):
    if text[index] == "`":
        index += 1
        while index < len(text) and text[index] != "`":
            index += 2 if text[index] == "\\" else 1
        return index + 1 if index < len(text) else None
    depth, index = 1, index + 2
    while index < len(text):
        char = text[index]
        if char == "\\":
            index += 2
        elif char == "'":
            index = text.find("'", index + 1) + 1
            if not index:
                return None
        elif char == '"':
            index = quote_end(text, index + 1)
            if index is None:
                return None
        else:
            depth += {"(": 1, ")": -1}.get(char, 0)
            index += 1
            if not depth:
                return index
    return None


def commands_in(text, locate=True):
    found, quoted = [], []
    stack = []
    words, word = Command(), None
    index, length = 0, len(text)
    left_open = 0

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
        words = Command()

    def leave():
        nonlocal words, word
        close_command()
        words, word, opened_by, before = stack.pop()
        named = located_program(found[before]) if len(found) == before + 1 else None
        if named and opened_by == "`":
            add(named)
        elif named and word and word[-1] == "$":
            word[-1] = named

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
                    continue
                close = None
                if left_open < OPEN_SUBSTITUTIONS_FOLLOWED and (text[end] == "`" or text.startswith("$(", end)):
                    close = substitution_end(text, end)
                    left_open += close is None
                close = close or end + 1
                inner.append(text[end:close])
                end = close
            body = "".join(inner)
            add((locate and located_in(body)) or body)
            quoted.append(body)
            index = end + 1
        elif char == "(" or (char == "$" and following == "("):
            if char == "$":
                add("$")
                index += 1
            stack.append((words, word, ")", len(found)))
            words, word = Command(), None
            index += 1
        elif char == ")":
            if stack and stack[-1][2] == ")":
                leave()
            else:
                close_command()
            index += 1
        elif char == "`":
            if stack and stack[-1][2] == "`":
                leave()
            else:
                stack.append((words, word, "`", len(found)))
                words, word = Command(), None
            index += 1
        elif char in "<>":
            numbered = word is not None and "".join(word).isdigit()
            close_word()
            if words.redirected is None:
                words.redirected = len(words) - int(numbered)
            index += 2 if following == "&" else 1
        elif char in " \t" or (char == "\n" and stack):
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
        words, word = stack.pop()[:2]
        close_command()
    return found, quoted


def git_pushes(words, index):
    plain = []
    while index < len(words) and len(plain) < 2:
        if words[index] in GIT_VALUE_OPTIONS:
            index += 2
        elif words[index].startswith("-"):
            index += 1
        else:
            plain.append(words[index].lower())
            index += 1
    if plain[:1] in (["push"], ["send-pack"]):
        return True
    return plain[:1] in (["subtree"], ["lfs"]) and plain[1:] == ["push"]


def gh_api_reads(words, index, verdicts):
    passed, reads = [], True
    while index < len(words) and reads:
        if index in verdicts:
            reads = verdicts[index]
            break
        passed.append(index)
        word = words[index]
        name, _, value = word.partition("=")
        if word in ("-X", "--method"):
            reads = words[index + 1 : index + 2] in (["GET"], ["get"])
            index += 2
        elif name == "--method":
            reads = value.upper() == "GET"
            index += 1
        elif word.startswith("-X"):
            reads = word[2:].upper() == "GET"
            index += 1
        elif word in GH_API_VALUE_FLAGS:
            index += 2
        else:
            reads = name in GH_API_VALUE_FLAGS or word in GH_API_PLAIN_FLAGS or not word.startswith("-")
            index += 1
    for position in passed:
        verdicts[position] = reads
    return reads


def subcommands(words, index, most):
    chain, options = [words[index]], 0
    index += 1
    while index < len(words) and len(chain) < most:
        word = words[index]
        if word.startswith("-"):
            if not options and chain[-1] in READ_VERBS:
                break
            options += 1
            if options > OPTIONS_PASSED_OVER:
                return [], options
            index += 1
            if index < len(words) and not words[index].startswith("-") and not SUBCOMMAND_WORD.match(words[index]):
                index += 1
        elif SUBCOMMAND_WORD.match(word):
            chain.append(word)
            index += 1
        else:
            break
    return chain, options


def known_read(program, words, index, verdicts):
    if program == "gh":
        if words[index] == "api":
            return gh_api_reads(words, index + 1, verdicts)
        if words[index] in ("search", "status"):
            return True
        chain, options = subcommands(words, index, 2)
        return chain[1] in GH_READS if len(chain) == 2 else bool(chain) and not options
    chain, options = subcommands(words, index, SUBCOMMANDS_READ)
    if len(chain) == 1:
        return not options
    return 1 < len(chain) < SUBCOMMANDS_READ and chain[-1] in READ_VERBS


def passes(program, groups, words, index, verdicts, at_head):
    options = 0
    while index < len(words) and words[index].startswith("-"):
        options += 1
        if options > OPTIONS_PASSED_OVER:
            return False
        index += 1
        if index < len(words) and not words[index].startswith("-") and words[index] not in groups:
            index += 1
    if index == len(words):
        return True
    if words[index] not in groups:
        return not at_head or words[index + 1 : index + 2] in ([verb] for verb in (GH_READS if program == "gh" else READ_VERBS))
    return known_read(program, words, index, verdicts)


def refusal_of_words(words, heads_count):
    verdicts = {}
    head = 0
    while heads_count and head < len(words) and ASSIGNMENT.match(words[head]):
        head += 1
    for index, word in enumerate(words):
        program = os.path.basename(word).lower()
        if program == "git" and git_pushes(words, index + 1):
            return PUSH_REFUSED
        groups = PROGRAM_GROUPS.get(program)
        if groups and not passes(program, groups, words, index + 1, verdicts, heads_count and index == head):
            return (
                "a call of `" + program + "` is let through only where it is a known read: "
                "read a ticket or a pull request with `context-central fetch`, "
                "and reword a command that only names the program"
            )
    return None


def refusal_of_commands(text, depth, heads_count):
    commands, quoted = commands_in(text.translate(LIST_MARKS))
    for words in commands:
        why = refusal_of_words(words, heads_count)
        if why:
            return why
    if depth < NESTING_LIMIT:
        for body in quoted:
            read_again = [(body, False)] if any(mark in body for mark in " \t\n;&|") else []
            for inner, as_a_command in read_again + [(inside, True) for inside in substitution_bodies(body)]:
                why = refusal_of_commands(inner, depth + 1, as_a_command)
                if why:
                    return why
    return None


def refusal_of_text(text):
    if LITERAL_PUSH.search(text):
        return PUSH_REFUSED
    return refusal_of_commands(text, 0, True)


def tool_writes(tool):
    words = [word.lower() for word in NAME_WORDS.findall(tool.rsplit("__", 1)[-1])]
    return bool(words) and (words[0] in WRITING_WORDS or words[-1] == "write")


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
    except (ValueError, RecursionError):
        return None
    return payload if isinstance(payload, dict) else None


def refusal_of_call(payload):
    tool = payload.get("tool_name") or ""
    tool_input = payload.get("tool_input")
    if tool.startswith("mcp__"):
        return "a tool of a server that writes is not used in a pod run" if tool_writes(tool) else None
    for field in SCANNED_FIELDS:
        if field in dict(tool_input):
            why = refusal_of_text(tool_input[field] + "")
            if why:
                return why
    return None


def marker_for_session(payload):
    folders = [os.environ.get("CLAUDE_PROJECT_DIR")]
    try:
        folders.append(os.getcwd())
    except OSError:
        pass
    if payload and isinstance(payload.get("cwd"), str):
        folders.append(payload["cwd"])
    for folder in folders:
        try:
            marker = marker_in_force([folder])
        except (OSError, ValueError):
            continue
        if marker:
            return marker
    return None


def answer_hook(raw):
    payload = read_payload(raw)
    marker = marker_for_session(payload)
    if not marker:
        return 0
    not_put_back = put_back(marker)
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
        why = not_put_back or refusal_of_call(payload)
    except Exception:
        why = "the guard could not read this call, so it fails closed"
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


def shell_quoted(words):
    return "'" + words.replace("'", "'\\''") + "'"


def push_hook_text(marker):
    words = ADVICE.format(marker=marker, why=PUSH_HOOK_WHY) + " Only the owner lifts these bounds."
    return "#!/bin/sh\nprintf '%s\\n' " + shell_quoted(words) + " >&2\nexit 1\n"


def write_hook(path, text):
    try:
        with open(path + ".new", "w", encoding="utf-8") as handle:
            handle.write(text)
        os.chmod(path + ".new", 0o755)
        os.replace(path + ".new", path)
    finally:
        if os.path.lexists(path + ".new"):
            os.remove(path + ".new")


def write_hooks(hooks, marker, others=(), only_missing=False):
    os.makedirs(hooks, exist_ok=True)
    write_hook(os.path.join(hooks, PUSH_HOOK), push_hook_text(marker))
    for name in set(GIT_HOOK_NAMES).union(others) - {PUSH_HOOK}:
        if not (only_missing and os.path.lexists(os.path.join(hooks, name))):
            write_hook(os.path.join(hooks, name), PASS_THROUGH.format(own=shell_quoted(hooks)))


def put_back(marker):
    git_folder = os.path.dirname(marker)
    if not os.path.isfile(os.path.join(git_folder, HOOKS_CONFIG)):
        return None
    hooks = os.path.join(git_folder, HOOKS_FOLDER)
    push_hook = os.path.join(hooks, PUSH_HOOK)
    try:
        with open(push_hook, encoding="utf-8") as handle:
            if handle.read() == push_hook_text(marker) and os.access(push_hook, os.X_OK):
                return None
    except (OSError, ValueError):
        pass
    try:
        write_hooks(hooks, marker, only_missing=True)
    except OSError as problem:
        return "the push hook could not be put back (" + str(problem) + "), so the guard fails closed"
    return None


def hooks_of_the_repository(folder, hooks, common):
    code, listed, _ = git("-C", folder, "config", "--type=path", "--get-all", "core.hooksPath")
    named = [path for path in listed.splitlines() if path and path != hooks] if code == 0 else []
    theirs = os.path.join(os.path.abspath(folder), named[-1]) if named else os.path.join(common, "hooks")
    try:
        names = os.listdir(theirs)
    except OSError:
        return []
    return [
        name
        for name in names
        if not name.endswith(".sample") and os.path.isfile(os.path.join(theirs, name)) and os.access(os.path.join(theirs, name), os.X_OK)
    ]


def git(*arguments):
    import subprocess

    done = subprocess.run(["git", *arguments], capture_output=True, encoding="utf-8", errors="replace")
    return done.returncode, done.stdout.strip(), done.stderr.strip()


def is_main_checkout(folder):
    return os.path.isdir(os.path.join(os.path.abspath(folder), ".git"))


def shared_config_and_name(folder, git_folder):
    code, common, said = git("-C", folder, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if code:
        return None, None, "git could not read " + folder + " (" + said + ")"
    name = os.path.relpath(os.path.realpath(git_folder), os.path.realpath(common))
    if name.startswith(os.pardir):
        return None, None, folder + " keeps its git folder outside its repository's"
    return os.path.join(common, "config"), name, None


def include_key(name):
    return "includeIf.gitdir:./" + name + ".path"


def hooks_folder_git_names(folder):
    code, named, said = git("-C", folder, "rev-parse", "--path-format=absolute", "--git-path", "hooks")
    return (None, said) if code else (named, None)


def take_out_includes_of_trees_that_are_gone(shared):
    code, listed, _ = git("config", "--file", shared, "-z", "--get-regexp", OWN_INCLUDES)
    for entry in listed.split("\0") if code == 0 else []:
        key, _, value = entry.partition("\n")
        name = key[len("includeif.gitdir:./") : -len(".path")]
        ours = value == name + "/" + HOOKS_CONFIG
        if ours and not os.path.isdir(os.path.join(os.path.dirname(shared), name)):
            code, _, said = git("config", "--file", shared, "--unset-all", include_key(name))
            if code:
                return said
    return None


def bind_git(folder, marker, undo):
    git_folder = os.path.dirname(marker)
    hooks = os.path.join(git_folder, HOOKS_FOLDER)
    settings = os.path.join(git_folder, HOOKS_CONFIG)
    shared, name, problem = shared_config_and_name(folder, git_folder)
    if problem:
        return problem
    if not os.path.lexists(hooks):
        undo.append(lambda: shutil.rmtree(hooks, ignore_errors=True))
    write_hooks(hooks, marker, hooks_of_the_repository(folder, hooks, os.path.dirname(shared)))
    if not os.path.lexists(settings):
        undo.append(lambda: os.path.lexists(settings) and os.remove(settings))
    code, _, said = git("config", "--file", settings, "core.hooksPath", hooks)
    if code:
        return "the run's config file could not be written (" + said + ")"
    said = take_out_includes_of_trees_that_are_gone(shared)
    key = include_key(name)
    had = git("config", "--file", shared, "--get", key)[0] == 0
    if not said:
        code, _, said = git("config", "--file", shared, "--replace-all", key, name + "/" + HOOKS_CONFIG)
    if said:
        return "the repository's config could not be written (" + said + ")"
    if not had:
        undo.append(lambda: git("config", "--file", shared, "--unset-all", key))
    named, said = hooks_folder_git_names(folder)
    if not named or os.path.realpath(named) != os.path.realpath(hooks):
        return "git names " + (named or said) + " as the hooks folder of " + folder + " and not the run's own, so it would refuse no push"
    return None


def set_marker(folder, text_file):
    marker = marker_for_tree(folder)
    if not marker:
        return fail(folder + " is no git work tree, so nothing was set")
    if is_main_checkout(folder):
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
    undo = []
    try:
        problem = bind_git(folder, marker, undo)
    except OSError as error:
        problem = "`git` could not be started or a file of the run could not be written (" + str(error) + ")"
    if problem:
        try:
            for step in reversed(undo):
                step()
        except OSError:
            pass
        return fail(problem + ", so nothing was set")
    with open(marker, "w", encoding="utf-8") as handle:
        handle.write(text)
    print(marker)
    return 0


def show_marker(folder):
    marker = marker_for_tree(folder)
    if not marker or not os.path.isfile(marker):
        print("not bounded")
        return 1
    print("bounded " + marker)
    hooks = os.path.join(os.path.dirname(marker), HOOKS_FOLDER)
    try:
        named, said = hooks_folder_git_names(folder)
    except OSError as error:
        named, said = None, "`git` could not be started (" + str(error) + ")"
    if named and os.path.realpath(named) == os.path.realpath(hooks):
        return 0
    why = "it names " + named + " as the hooks folder, and not the run's own" if named else said
    print("git refuses no push here: " + why + ". Run `set` again.")
    return 1


def clear_marker(folder):
    marker = marker_for_tree(folder)
    if not marker or is_main_checkout(folder):
        return 0
    git_folder = os.path.dirname(marker)
    try:
        shared, name, problem = shared_config_and_name(folder, git_folder)
        if not problem and git("config", "--file", shared, "--get", include_key(name))[0] == 0:
            code, _, said = git("config", "--file", shared, "--unset-all", include_key(name))
            problem = (said or "git config exited " + str(code)) if code else None
    except OSError as error:
        problem = "`git` could not be started (" + str(error) + ")"
    if problem:
        return fail(
            "the run's include could not be taken out of the repository's config (" + problem + "), "
            "so " + folder + " is still bounded and nothing was removed"
        )
    for left in (MARKER_NAME, HOOKS_CONFIG):
        if os.path.lexists(os.path.join(git_folder, left)):
            os.remove(os.path.join(git_folder, left))
    shutil.rmtree(os.path.join(git_folder, HOOKS_FOLDER), ignore_errors=True)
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
    return answer_hook(sys.stdin.buffer.read().decode("utf-8", "replace"))


sys.exit(main())
