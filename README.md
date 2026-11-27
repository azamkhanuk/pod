# pod

A personal skill. `/pod` and one piece of work makes the session it is typed in the coordinator of a run: each step of context-central is done by a fresh worker that Orca starts, the coordinator answers a worker only where the owner's instructions give the answer, and the run ends at local commits and clears up after itself.

## What is here

- `skills/pod/`: the skill, in the open skill format.
- `hooks/pod-bounds.py`: the program that holds a run's bounds. Claude Code calls it as a hook, and in a work tree that carries a run's marker it refuses a push, a write through `gh`, `acli` or `az`, and a tool of a server that writes. At a session's start it gives a worker in such a work tree its standing text. Called with words after its name, it sets, shows or clears a work tree's marker.
- `install.sh`: links the skill and the program into place and adds the hook entries.
- `test/`: runs the two programs as processes.

## Install

```sh
./install.sh
./install.sh --check
```

The first makes four links, `~/.agents/skills/pod`, `~/.claude/skills/pod`, `~/.copilot/skills/pod` and `~/.claude/hooks/pod-bounds.py`, and adds two hook entries to `~/.claude/settings.json`, with a copy of that file kept beside it, as `settings.json.bak-<date>-pod`, the first time it is changed on a day. The second changes nothing, and ends `All good.` where everything is in place.

`--config-dir <folder>` adds the hook entries to the settings of a second Claude Code settings folder as well.

## Bounds

```sh
/usr/bin/python3 -I hooks/pod-bounds.py set --worktree <folder> --text-file <file>
/usr/bin/python3 -I hooks/pod-bounds.py show --worktree <folder>
/usr/bin/python3 -I hooks/pod-bounds.py clear --worktree <folder>
```

The marker is a file in the work tree's own git folder, so nothing is written in the working tree and git removes it with the work tree. `set` refuses where the hook entries are not in the settings, since the bounds would not hold.

## Tests

```sh
/usr/bin/python3 -m unittest discover -s test
sh -n install.sh
```
