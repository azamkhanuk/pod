# pod

`/pod` runs one piece of work from its ticket to finished local commits, in the one session it is typed in. Nothing leaves the machine until you type `ship`.

It only works with [Orca](https://github.com/stablyai/orca) and [context-central](https://github.com/azamkhanuk/context-central).

It works best when the work already has a work item in context-central.

## Install

```sh
./install.sh
./install.sh --check
```

## Use

Type `/pod` in a session, followed by a ticket, a work item's name, or what is to be done:

```
/pod PROJ-123
/pod fix-login-timeout
/pod add a retry to the export job
```

When it is done, check the commits and type `ship` to push them.
