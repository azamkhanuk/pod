#!/bin/sh
set -eu

usage() {
  echo "usage: install.sh [--check] [--config-dir <folder>]..." >&2
  exit 2
}

repo=$(cd "$(dirname "$0")" && pwd -P)
python=/usr/bin/python3
program="$repo/hooks/pod-bounds.py"
check=0
failed=0
folders="$HOME/.claude"

while [ $# -gt 0 ]; do
  case "$1" in
    --check) check=1 ;;
    --config-dir)
      [ $# -ge 2 ] || usage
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

link() {
  place=$1
  target=$2
  if [ -L "$place" ] && [ "$(readlink "$place")" = "$target" ]; then
    echo "ok $place"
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

link "$HOME/.agents/skills/pod" "$repo/skills/pod"
link "$HOME/.claude/skills/pod" "../../.agents/skills/pod"
link "$HOME/.copilot/skills/pod" "../../.agents/skills/pod"
link "$HOME/.claude/hooks/pod-bounds.py" "$program"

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
  "$python" -I "$program" hook-entry "$action" --settings "$folder/settings.json" || failed=1
done
IFS=$old_ifs

[ "$failed" -eq 0 ] || exit 1
echo "All good."
