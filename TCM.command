#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export FX_MOTORFEST_QUICK=1
exec /bin/bash ./모터페스트.command
