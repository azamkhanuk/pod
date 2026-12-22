# pod

`/pod` runs one piece of work from its ticket to finished local commits, in the one session it is typed in. Nothing leaves the machine until you type `ship`.

It needs [context-central](https://github.com/azamkhanuk/context-central), which is installed with it. [Orca](https://github.com/stablyai/orca) is optional.

It works best when the work already has a work item in context-central.

## Install

pod is a Claude Code plugin for macOS. It needs git and `/usr/bin/python3`, which both come with `xcode-select --install`.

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

When it is done, check the commits and type `ship` to push them.

## Update

```sh
claude plugin marketplace update azamkhanuk
claude plugin update pod@azamkhanuk
```

## If you installed pod with `install.sh`

Install the plugin, then run this from a checkout of this repository. It takes out the old links and hook entries, and keeps a copy of your settings beside them.

```sh
/usr/bin/python3 scripts/remove-old-install.py
```

Add `--config-dir <folder>` for a second Claude Code settings folder.

## Licence

[MIT](LICENSE).
