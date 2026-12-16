#!/bin/bash
# Launch voxtype with the stock small.en model.
#
# Usage: ./scripts/voxtype-stock.sh [1|2|3] [debug]
#
#   1|2|3 : which log files to write — 1 session, 2 RealtimeSTT, 3 both.
#           Omit it and nothing is written. See docs/privacy.md.
#   debug : transcribe and print, but do not type.
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/_voxtype-common.sh"
voxtype_launch "$MODELS_DIR/small.en" "$@"
