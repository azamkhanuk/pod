#!/bin/sh
set -eu

cd "$(dirname "$0")/.."
{ find src -name '*.rs' && ls Cargo.toml Cargo.lock rust-toolchain.toml scripts/build.sh; } |
  LC_ALL=C sort | xargs shasum -a 256 | shasum -a 256 | cut -d ' ' -f 1
