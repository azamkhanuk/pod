# Changelog

## 0.4.4

- The program is built and tested on the author's Mac again, and is on `main` beside the source it was built from. A release no longer waits for a Mac of GitHub's. The bounds work as they did.

## 0.4.3

- GitHub now builds the program and puts out each release, once the checks pass on `main`. Each one is on the repository's Releases page.
- A run is refused a write through `gh event`, a new command of `gh`, where another program starts it, as in `sudo gh event`. It was refused by itself already.

## 0.4.2

- pod holds no Python any more: the old program, its tests, and the script that took out an install made with `install.sh` are gone. The bounds work as they did.

## 0.4.1

- When a run is done, `/rollout` pushes its branch and opens the pull request. It takes the place of `ship`, a name Claude Code now uses for a command of its own.
- `/tidy` removes the run's work tree and keeps the branch. It takes the place of `clear up`, which `/clear` stood in the way of.

## 0.4.0

- pod needs a Mac with Apple silicon, an M1 or later, and Claude Code 2.1.295 or later. On an Intel Mac its program does not start.
- The program that holds the bounds is written in Rust and comes ready built. It judges a call in about 5 milliseconds, where it took about 90, and pod no longer needs Python.
- A command is refused where pod's own program is missing, crashes or takes more than ten seconds. Before, the command ran unseen. This holds for every session, and `claude plugin disable pod@azamkhanuk` in a terminal takes it away.
- In a bounded work tree a server's tool is let through only where its name says that it reads: its first word is one of `get`, `list`, `read`, `search`, `find`, `query`, `count`, `describe`, `discover`, `view`, `show` and `fetch`, and no word of it is one that writes. Before, a tool was refused only where its name said that it writes, so tools that share, publish or deploy were let through. The refusal names the tool.
- Serena's tools are let through, since they change only files on this Mac, but for those that run a shell command.
- A work tree that 0.1.1 bounded stays bounded, and either version shows and clears what the other set.
- `pod-bounds set` and `pod-bounds clear` wait for one that is at work on the same work tree, and a second `set` that fails leaves the bounds of the first.
- A push that a letter outside ASCII touches, as in `git pushé`, is refused in a bounded work tree, and so is a command with more than 400 substitutions nested in quotes.

## 0.1.1

- pod is under the MIT licence.
- A refusal says to tell the owner what was refused, and no longer names a coordinator.

## 0.1.0

- pod is a Claude Code plugin, installed from the `azamkhanuk` marketplace with context-central beside it. It writes nothing into your settings.
- The bounds of a run are set with `pod-bounds`, a command the plugin brings, which refuses where the plugin is not on in the session.
- `install.sh` is gone. `scripts/remove-old-install.py` takes out what it put in place.
