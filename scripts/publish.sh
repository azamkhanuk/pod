#!/bin/sh
set -eu

cd "$(dirname "$0")/.."

version_on() {
  git show "$1:.claude-plugin/plugin.json" | sed -n 's/^ *"version": *"\([^"]*\)".*/\1/p'
}

new=$(version_on HEAD)
tag=pod--v$new
if [ "$(version_on origin/release)" != "$new" ]; then
  if git merge-base --is-ancestor HEAD origin/release; then
    echo "a later version than $new is out already, so nothing was published"
    exit 0
  fi
  git branch --quiet --force release origin/release
  scripts/release.sh
  git push --quiet origin release
fi

if ! git ls-remote --exit-code --tags origin "refs/tags/$tag" >/dev/null; then
  git tag --annotate "$tag" --message "pod $new" origin/release
  git push --quiet origin "refs/tags/$tag"
fi

if gh release view "$tag" >/dev/null 2>&1; then
  echo "$tag is out already, so nothing was published"
  exit 0
fi
notes=$(awk -v heading="## $new" '$0 == heading { on = 1; next } /^## / { on = 0 } on && (NF || begun) { begun = 1; print }' CHANGELOG.md)
gh release create "$tag" --verify-tag --title "pod $new" --notes "$notes"
