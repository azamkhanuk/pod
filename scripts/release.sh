#!/bin/sh
set -eu

cd "$(dirname "$0")/.."

refuse() {
  echo "release: $1, so nothing was released" >&2
  exit 1
}

version_on() {
  git show "$1:.claude-plugin/plugin.json" | sed -n 's/^ *"version": *"\([^"]*\)".*/\1/p'
}

[ "$(git branch --show-current)" = main ] || refuse "this checkout is not on main"
[ -z "$(git status --porcelain)" ] || refuse "main has work that is not committed"
source=$(git rev-parse main)
git show-ref --quiet --verify refs/heads/release || refuse "there is no branch release here"
if git worktree list --porcelain | grep -qxF "branch refs/heads/release"; then
  refuse "release is checked out in another work tree"
fi
if git show-ref --quiet --verify refs/remotes/origin/release; then
  git merge-base --is-ancestor origin/release release || refuse "release lacks commits that origin/release has"
fi
new=$(version_on main)
released=$(version_on release)
highest=$(printf '%s\n' "$released" "$new" | sort -V | tail -n 1)
[ "$new" != "$released" ] && [ "$new" = "$highest" ] || refuse "version $new is not higher than the $released on release"
grep -qxF "## $new" CHANGELOG.md || refuse "CHANGELOG.md has no lines for $new"

scripts/build.sh || refuse "the program could not be built"
POD_BOUNDS_PROGRAM=$PWD/bin/pod-bounds
export POD_BOUNDS_PROGRAM
cargo test --locked || refuse "the Rust tests fail against the built program"
/usr/bin/python3 -m unittest discover -s test || refuse "the Python tests fail against the built program"

[ "$(git rev-parse main)" = "$source" ] && [ -z "$(git status --porcelain)" ] ||
  refuse "main changed while the program was built and tried"

folder=$(mktemp -d "${TMPDIR:-/tmp}/pod-release.XXXXXX")
trap 'git worktree remove --force "$folder"' EXIT
git worktree add --quiet --detach "$folder" release
git -C "$folder" merge --quiet --no-ff --no-commit "$source" || refuse "main could not be merged into release"
mkdir -p "$folder/bin"
cp bin/pod-bounds "$folder/bin/pod-bounds"
git -C "$folder" add --force bin/pod-bounds
[ "$(git -C "$folder" diff --cached --name-only "$source")" = bin/pod-bounds ] ||
  refuse "release would differ from main by more than the program"
git -C "$folder" commit --quiet -m "chore: release $new" || refuse "the release could not be committed"
git -C "$folder" fetch --quiet . HEAD:release || refuse "the branch release could not be moved"
trap - EXIT

echo "release $new is committed on release, in $folder"
echo "Scan that folder for names. Then, on the owner's yes:"
echo "  git push origin main release"
echo "  git worktree remove $folder"
