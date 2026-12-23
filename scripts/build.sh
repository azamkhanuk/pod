#!/bin/sh
set -eu

cd "$(dirname "$0")/.."

refuse() {
  echo "build: $1, so bin/pod-bounds was left as it was" >&2
  exit 1
}

target=aarch64-apple-darwin
separator=$(printf '\037')
flags="--remap-path-prefix=$HOME=/home${separator}--remap-path-prefix=$PWD=/pod"
built=target/$target/release/pod-bounds
source=$(scripts/source.sh)
rm -f "$built"
CARGO_ENCODED_RUSTFLAGS=$flags cargo build --release --locked --target "$target" --target-dir target
if grep -qaF -- "$HOME" "$built"; then
  refuse "the program holds the path of the home folder"
fi
POD_BOUNDS_PROGRAM="$PWD/$built" cargo test --locked || refuse "the tests fail against the program"
mkdir -p bin
cp "$built" bin/.pod-bounds.new
mv -f bin/.pod-bounds.new bin/pod-bounds
echo "$source" >bin/pod-bounds.source
