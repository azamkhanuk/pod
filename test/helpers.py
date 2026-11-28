import json
import os
import subprocess
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PROGRAM = REPO / "hooks" / "pod-bounds.py"
INSTALL = REPO / "install.sh"
PYTHON = "/usr/bin/python3"
HOOK_COMMAND = '/usr/bin/python3 -I "$HOME/.claude/hooks/pod-bounds.py"'
STANDING_TEXT = "The bounds of this run.\nMake local commits only.\n"


def scratch(test):
    folder = tempfile.TemporaryDirectory()
    test.addCleanup(folder.cleanup)
    return Path(folder.name).resolve()


def environment(home, extra=None):
    env = {"PATH": os.environ["PATH"], "HOME": str(home)}
    env.update(extra or {})
    return env


def run_program(home, args=(), stdin="", cwd=None, extra=None, timeout=60):
    result = subprocess.run(
        [PYTHON, "-I", str(PROGRAM), *args],
        input=stdin if isinstance(stdin, bytes) else stdin.encode(),
        capture_output=True,
        cwd=str(cwd or home),
        env=environment(home, extra),
        timeout=timeout,
    )
    result.stdout = result.stdout.decode()
    result.stderr = result.stderr.decode()
    return result


def run_program_in_a_removed_folder(home, stdin, extra=None):
    gone = home / "removed-under-the-hook"
    gone.mkdir()
    started_there = 'cd "$1" && rmdir "$1" && exec "$2" -I "$3"'
    result = subprocess.run(
        ["/bin/sh", "-c", started_there, "sh", str(gone), PYTHON, str(PROGRAM)],
        input=stdin.encode(),
        capture_output=True,
        cwd=str(home),
        env=environment(home, extra),
        timeout=60,
    )
    result.stdout = result.stdout.decode()
    result.stderr = result.stderr.decode()
    return result


def run_install(home, args=(), extra=None):
    return subprocess.run(
        ["/bin/sh", str(INSTALL), *args],
        capture_output=True,
        text=True,
        cwd=str(home),
        env=environment(home, extra),
    )


def make_work_tree(root):
    main = root / "main"
    side = root / "side"
    subprocess.run(["git", "init", "-q", str(main)], check=True, env=environment(root))
    subprocess.run(
        ["git", "-C", str(main), "worktree", "add", "-q", "--orphan", "-b", "side", str(side)],
        check=True,
        env=environment(root),
    )
    return main, side


def run_git(home, folder, *args, stdin=None, extra=None, cwd=None):
    place = [] if cwd else ["-C", str(folder)]
    return subprocess.run(
        ["git", *place, *args],
        capture_output=True,
        text=True,
        input=stdin,
        cwd=str(cwd or home),
        env=environment(home, extra),
    )


def make_remote(home, main):
    remote = home / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True, env=environment(home))
    subprocess.run(["git", "-C", str(main), "remote", "add", "origin", str(remote)], check=True, env=environment(home))
    return remote


def blob(home, folder, words):
    return run_git(home, folder, "hash-object", "-w", "--stdin", stdin=words).stdout.strip()


def remote_refs(home, remote):
    return run_git(home, remote, "for-each-ref", "--format=%(refname)").stdout.split()


def git_folder_of(main, name="side"):
    return main / ".git" / "worktrees" / name


def settings_file(home):
    return home / ".claude" / "settings.json"


def add_hook_entries(home):
    settings_file(home).parent.mkdir(parents=True, exist_ok=True)
    result = run_program(home, ["hook-entry", "add", "--settings", str(settings_file(home))])
    assert result.returncode == 0, result.stderr


def bounded_tree(test):
    home = scratch(test)
    main, side = make_work_tree(home)
    add_hook_entries(home)
    text = home / "standing.md"
    text.write_text(STANDING_TEXT)
    result = run_program(home, ["set", "--worktree", str(side), "--text-file", str(text)])
    assert result.returncode == 0, result.stderr
    return home, main, side


def tool_call(folder, tool, tool_input):
    return json.dumps(
        {
            "hook_event_name": "PreToolUse",
            "tool_name": tool,
            "tool_input": tool_input,
            "cwd": str(folder),
        }
    )


def shell_call(folder, command):
    return tool_call(folder, "Bash", {"command": command})


def session_start(folder):
    return json.dumps({"hook_event_name": "SessionStart", "source": "startup", "cwd": str(folder)})


def decision(result):
    if not result.stdout.strip():
        return None
    return json.loads(result.stdout)["hookSpecificOutput"].get("permissionDecision")
