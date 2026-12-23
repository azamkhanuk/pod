# pod

`/pod` runs one piece of work from its ticket to finished local commits, in the one session it is typed in. Nothing leaves the machine until you type `/rollout`.

It needs [context-central](https://github.com/azamkhanuk/context-central), which is installed with it. [Orca](https://github.com/stablyai/orca) is optional.

It works best when the work already has a work item in context-central.

## Install

pod is a Claude Code plugin for Macs with Apple silicon, which are the M1 and later. Do not install it on an Intel Mac: its program does not start there, and Claude Code then refuses the commands of every session. It needs Claude Code 2.1.295 or later, and git, which comes with `xcode-select --install`.

```sh
claude plugin marketplace add azamkhanuk/claude-plugins
claude plugin install pod@azamkhanuk
```

Then start a new session.

## Use

Type `/pod` in a session, followed by a ticket, a work item's name, or what is to be done:

```
/pod PROJ-123
/pod fix-login-timeout
/pod add a retry to the export job
```

When it is done, check the commits. Then type one of these in the same session:

- `/rollout` pushes the branch and opens the pull request.
- `/tidy` removes the work tree and keeps the branch.

Where another command on your machine has one of these names, put `pod:` in front, as in `/pod:rollout`.

## Update

```sh
claude plugin marketplace update azamkhanuk
claude plugin update pod@azamkhanuk
```

## If every command is refused

pod's program is asked before each command, in every session. Where it cannot answer, the command is refused, and the refusal says `blocking because onFailure is "block"`. Take pod out from a terminal, and put it back once it is mended:

```sh
claude plugin disable pod@azamkhanuk
claude plugin enable pod@azamkhanuk
```

## Build

`scripts/build.sh` builds the program, runs the tests against it and puts it in `bin/`, which is committed with the source it was built from. It needs a Mac with Apple silicon and Rust, from [rustup](https://rustup.rs).

A push to `main` that raises the version in `.claude-plugin/plugin.json`, with a section for it in `CHANGELOG.md`, goes out by itself once the checks pass. The `release` branch follows `main` and is never merged or pushed to by hand.

## Licence

[MIT](LICENSE).
