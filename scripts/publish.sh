#!/bin/sh
set -eu

cd "$(dirname "$0")/.."
version=$(sed -n 's/^ *"version": *"\([^"]*\)".*/\1/p' .claude-plugin/plugin.json)
tag=pod--v$version

if ! git ls-remote --exit-code --tags origin "refs/tags/$tag" >/dev/null; then
  git tag --annotate "$tag" --message "pod $version"
  git push --quiet origin "refs/tags/$tag"
fi

if ! gh release view "$tag" >/dev/null 2>&1; then
  notes=$(awk -v heading="## $version" '$0 == heading { on = 1; next } /^## / { on = 0 } on && (NF || begun) { begun = 1; print }' CHANGELOG.md)
  gh release create "$tag" --verify-tag --title "pod $version" --notes "$notes"
fi

git fetch --quiet origin "+refs/tags/$tag:refs/tags/$tag" "+refs/heads/release:refs/remotes/origin/release"
if git merge-base --is-ancestor "$tag" origin/release; then
  echo "$tag is out already"
else
  git push --quiet origin "$tag^{commit}:refs/heads/release"
  echo "$tag is out"
fi
