# pod

A personal skill. `/pod` and one piece of work takes it from its ticket to finished local commits in the session it is typed in: each step of context-central is done by an agent of that session, in one work tree, the run settles what it can and asks only what would change the result, and nothing leaves the machine until the owner types `ship`. It can be typed at an estate's root or in any of its repositories.

## What is here

- `skills/pod/`: the skill, in the open skill format.
- `hooks/pod-bounds.py`: the program that holds a run's bounds. Claude Code calls it as a hook, and in a work tree that carries a run's marker it refuses a push, a write through `gh`, `acli` or `az`, and a tool of a server that writes. At a session's start in such a work tree, and after a compaction there, it gives the session the run's bounds. Called with words after its name, it sets, shows or clears a work tree's bounds: the marker, and a hooks folder of the run's own through which git itself refuses a push from that work tree.
- `install.sh`: links the skill into place, copies the program beside the owner's other hooks and adds the hook entries.
- `test/`: runs the two programs as processes.

## Install

```sh
./install.sh
./install.sh --check
```

The first makes three links to the skill, `~/.agents/skills/pod`, `~/.claude/skills/pod` and `~/.copilot/skills/pod`, copies the bounds program to `~/.claude/hooks/pod-bounds.py`, and adds two hook entries to `~/.claude/settings.json`, with a copy of that file kept beside it, as `settings.json.bak-<date>-pod`, the first time it is changed on a day. The second changes nothing, and ends `All good.` where everything is in place.

The program is copied and not linked, because Claude Code runs it before every shell call of every session: a link would run whatever this checkout holds at that moment, and a checkout without the file would block them all. So after a change to `hooks/pod-bounds.py`, run `./install.sh` again. `./install.sh --check` says `differs` where the installed copy is out of date, and `broken` where a link points at nothing.

`--config-dir <folder>` adds the hook entries to the settings of a second Claude Code settings folder as well. The folder has to be there.

## Bounds

```sh
/usr/bin/python3 -I hooks/pod-bounds.py set --worktree <folder> --text-file <file>
/usr/bin/python3 -I hooks/pod-bounds.py show --worktree <folder>
/usr/bin/python3 -I hooks/pod-bounds.py clear --worktree <folder>
```

The marker is a file in the work tree's own git folder, so nothing is written in the working tree and git removes it with the work tree. `set` refuses where the hook entries are not in the settings, since the bounds would not hold.

`set` also has git itself refuse a push from that work tree, in every form of the command that runs git's hooks. It writes a hooks folder, `pod-hooks`, and a config file beside the marker, and adds two lines to the repository's own config: an include that names the config file for that one work tree. The folder's `pre-push` stops every push, and every other hook in it passes on to the repository's own hook of that name, so a repository's checks still run. The main checkout and every other work tree push as before. `clear` takes the two lines out again and leaves the config byte for byte as it was, and `show` exits 1 where the marker is there and git no longer names the run's folder.

What git's hook does not stop is a push that goes round git's hooks, such as `git push --no-verify` or `git send-pack`. The program refuses those where it reads them in a command, as it refuses a write through `gh`, `acli` or `az`: at the head of a command a call of one of the three passes only where it is a known read.

## Tests

```sh
/usr/bin/python3 -m unittest discover -s test
sh -n install.sh
```
