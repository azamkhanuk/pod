#!/bin/sh
set -eu

usage() {
  echo "usage: install.sh [--check] [--config-dir <folder>]..." >&2
  exit 2
}

repo=$(cd "$(dirname "$0")" && pwd -P)
python=${POD_PYTHON:-/usr/bin/python3}
program="$repo/hooks/pod-bounds.py"
check=0
failed=0
program_missing=0
folders="$HOME/.claude"

while [ $# -gt 0 ]; do
  case "$1" in
    --check) check=1 ;;
    --config-dir)
      [ $# -ge 2 ] || usage
      if [ -z "$2" ]; then
        echo "--config-dir was given no folder"
        exit 1
      fi
      folders="$folders
$2"
      shift
      ;;
    *) usage ;;
  esac
  shift
done

if [ ! -x "$python" ]; then
  echo "missing $python"
  exit 1
fi

for source in "$program" "$repo/skills/pod/SKILL.md"; do
  if [ ! -f "$source" ]; then
    echo "missing $source"
    exit 1
  fi
done

link() {
  place=$1
  target=$2
  if [ -L "$place" ] && [ "$(readlink "$place")" = "$target" ]; then
    if [ -e "$place" ]; then
      echo "ok $place"
    else
      echo "broken $place"
      failed=1
    fi
  elif [ -e "$place" ] || [ -L "$place" ]; then
    echo "in the way $place"
    failed=1
  elif [ "$check" -eq 1 ]; then
    echo "missing $place"
    failed=1
  else
    mkdir -p "$(dirname "$place")"
    ln -s "$target" "$place"
    echo "made $place"
  fi
}

copy() {
  place=$1
  source=$2
  if [ -f "$place" ] && [ ! -L "$place" ] && cmp -s "$source" "$place"; then
    echo "ok $place"
  elif [ -d "$place" ] && [ ! -L "$place" ]; then
    echo "in the way $place"
    failed=1
    program_missing=1
  elif [ "$check" -eq 1 ]; then
    if [ -e "$place" ] || [ -L "$place" ]; then
      echo "differs $place"
    else
      echo "missing $place"
    fi
    failed=1
  else
    mkdir -p "$(dirname "$place")"
    cp "$source" "$place.new"
    mv -f "$place.new" "$place"
    echo "made $place"
  fi
}

link "$HOME/.agents/skills/pod" "$repo/skills/pod"
link "$HOME/.claude/skills/pod" "../../.agents/skills/pod"
link "$HOME/.copilot/skills/pod" "../../.agents/skills/pod"
copy "$HOME/.claude/hooks/pod-bounds.py" "$program"

if [ "$check" -eq 1 ]; then
  action=check
else
  action=add
fi

old_ifs=$IFS
IFS='
'
for folder in $folders; do
  IFS=$old_ifs
  if [ "$folder" != "$HOME/.claude" ] && [ ! -d "$folder" ]; then
    echo "no such folder $folder"
    failed=1
  elif [ "$program_missing" -eq 1 ] && [ "$action" = add ]; then
    echo "no hook entries added to $folder/settings.json, which would name a program that is not there"
  else
    "$python" -I "$program" hook-entry "$action" --settings "$folder/settings.json" || failed=1
  fi
done
IFS=$old_ifs

[ "$failed" -eq 0 ] || exit 1
echo "All good."
