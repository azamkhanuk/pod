#!/bin/sh
set -eu

cd "$(dirname "$0")/.."
target=aarch64-apple-darwin
separator=$(printf '\037')
CARGO_ENCODED_RUSTFLAGS="--remap-path-prefix=$HOME=/home${separator}--remap-path-prefix=$PWD=/pod"
export CARGO_ENCODED_RUSTFLAGS
built=target/$target/release/pod-bounds
rm -f "$built"
cargo build --release --locked --target "$target" --target-dir target
if grep -qaF -- "$HOME" "$built"; then
  echo "build: the program holds the path of the home folder, so bin/pod-bounds was left as it was" >&2
  exit 1
fi
mkdir -p bin
cp "$built" bin/.pod-bounds.new
mv -f bin/.pod-bounds.new bin/pod-bounds
