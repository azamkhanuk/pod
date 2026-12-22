import argparse
import json
import os
import shutil
import sys
import tempfile
from datetime import date

HOME = os.path.expanduser("~")
LINKS = [os.path.join(HOME, folder, "skills", "pod") for folder in (".claude", ".copilot", ".agents")]
PROGRAM = os.path.join(HOME, ".claude", "hooks", "pod-bounds.py")


def is_ours(hook):
    return isinstance(hook, dict) and "pod-bounds.py" in str(hook.get("command", ""))


def without_ours(entries):
    kept = []
    for entry in entries:
        hooks = entry.get("hooks") if isinstance(entry, dict) else None
        if not isinstance(hooks, list) or not any(is_ours(hook) for hook in hooks):
            kept.append(entry)
            continue
        others = [hook for hook in hooks if not is_ours(hook)]
        if others:
            kept.append(dict(entry, hooks=others))
    return kept


def take_out_entries(data):
    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        return False
    changed = False
    for event, entries in list(hooks.items()):
        if not isinstance(entries, list):
            continue
        kept = without_ours(entries)
        if kept == entries:
            continue
        changed = True
        if kept:
            hooks[event] = kept
        else:
            del hooks[event]
    if changed and not hooks:
        del data["hooks"]
    return changed


def rewrite(path, was, data):
    copy = path + ".bak-" + date.today().isoformat() + "-pod-removed"
    if not os.path.exists(copy):
        shutil.copy2(path, copy)
    handle, temporary = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".settings-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        shutil.copymode(path, temporary)
        with open(path, "rb") as now:
            if now.read() != was:
                raise OSError("it changed while it was being read, so run this again")
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.remove(temporary)


def clean_settings(given):
    path = os.path.realpath(given)
    if not os.path.exists(path):
        return True
    try:
        with open(path, "rb") as handle:
            was = handle.read()
        data = json.loads(was.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("it is not a JSON object")
        if take_out_entries(data):
            rewrite(path, was, data)
            print("removed the hook entries in " + given)
    except (OSError, ValueError) as problem:
        print("left " + given + " as it is: " + str(problem), file=sys.stderr)
        return False
    return True


def remove_link(place):
    if os.path.islink(place) and os.readlink(place).endswith("/skills/pod"):
        os.remove(place)
        print("removed " + place)
    elif os.path.lexists(place):
        print("left " + place + ", which is not a link install.sh made")


def main():
    parser = argparse.ArgumentParser(description="Takes out what pod's install.sh put in place, for the plugin to stand in.")
    parser.add_argument("--config-dir", action="append", default=[], help="a second Claude Code settings folder")
    folders = [os.path.join(HOME, ".claude"), *parser.parse_args().config_dir]
    cleaned = [clean_settings(os.path.join(folder, "settings.json")) for folder in folders]
    if not all(cleaned):
        return 1
    for place in LINKS:
        remove_link(place)
    if os.path.lexists(PROGRAM):
        print("left " + PROGRAM + ": sessions open now may still call it, so delete it once they are closed")
    return 0


sys.exit(main())
