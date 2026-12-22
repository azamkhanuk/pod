import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PYTHON = "/usr/bin/python3"
TARGET = "aarch64-apple-darwin"
BUILD = ["cargo", "build", "--quiet", "--locked", "--target", TARGET, "--target-dir", "target"]
if "POD_BOUNDS_PROGRAM" not in os.environ:
    subprocess.run(BUILD, cwd=REPO, check=True)
BUILT = REPO / "target" / TARGET / "debug" / "pod-bounds"
PROGRAM = Path(os.environ.get("POD_BOUNDS_PROGRAM", BUILT)).resolve()
STANDING_TEXT = "The bounds of this run.\nMake local commits only.\n"


def scratch(test):
    folder = tempfile.TemporaryDirectory()
    test.addCleanup(folder.cleanup)
    return Path(folder.name).resolve()


def environment(home, extra=None):
    env = {"PATH": os.environ["PATH"] + os.pathsep + str(PROGRAM.parent), "HOME": str(home)}
    env.update(extra or {})
    return env


def run_program(home, args=(), stdin="", cwd=None, extra=None, timeout=60):
    result = subprocess.run(
        [PROGRAM, *args],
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
    started_there = 'cd "$1" && rmdir "$1" && shift && exec "$@"'
    result = subprocess.run(
        ["/bin/sh", "-c", started_there, "sh", str(gone), PROGRAM],
        input=stdin.encode(),
        capture_output=True,
        cwd=str(home),
        env=environment(home, extra),
        timeout=60,
    )
    result.stdout = result.stdout.decode()
    result.stderr = result.stderr.decode()
    return result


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


def path_with_a_stand_in_git(home, script):
    folder = home / "stand-in"
    folder.mkdir()
    stand_in = folder / "git"
    stand_in.write_text("#!/bin/sh\n" + script + '\nexec "' + shutil.which("git") + '" "$@"\n')
    stand_in.chmod(0o755)
    return os.pathsep.join([str(folder), os.environ["PATH"], str(PROGRAM.parent)])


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


def bounded_tree(test):
    home = scratch(test)
    main, side = make_work_tree(home)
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


def reason(result):
    return json.loads(result.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
