# Changelog

## 0.3.0

- A command is refused where pod's own program is missing, crashes or takes more than ten seconds. Before, the command ran unseen. This holds for every session, and `claude plugin disable pod@azamkhanuk` in a terminal takes it away.
- pod needs Claude Code 2.1.295 or later.

## 0.2.0

- pod needs a Mac with Apple silicon, an M1 or later. On an Intel Mac its program does not start.
- The program that holds the bounds is written in Rust and comes ready built. It judges a call in about 5 milliseconds, where it took about 90, and pod no longer needs Python.
- A work tree that 0.1.1 bounded stays bounded, and either version shows and clears what the other set.
- A push that a letter outside ASCII touches, as in `git pushé`, is refused in a bounded work tree, and so is a command with more than 400 substitutions nested in quotes.

## 0.1.1

- pod is under the MIT licence.
- A refusal says to tell the owner what was refused, and no longer names a coordinator.

## 0.1.0

- pod is a Claude Code plugin, installed from the `azamkhanuk` marketplace with context-central beside it. It writes nothing into your settings.
- The bounds of a run are set with `pod-bounds`, a command the plugin brings, which refuses where the plugin is not on in the session.
- `install.sh` is gone. `scripts/remove-old-install.py` takes out what it put in place.
