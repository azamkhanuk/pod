#!/bin/sh
set -eu

cd "$(dirname "$0")/.."
if ! [ -x bin/pod-bounds ] || [ "$(cat bin/pod-bounds.source)" != "$(scripts/source.sh)" ]; then
  echo "bin/pod-bounds is not built from this source: run scripts/build.sh and commit bin" >&2
  exit 1
fi
