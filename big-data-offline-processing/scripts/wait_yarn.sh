#!/bin/bash
set -euo pipefail
for i in $(seq 1 90); do
  if /opt/hadoop/bin/yarn node -list -states RUNNING 2>/dev/null | grep -Eq 'Total Nodes:[[:space:]]*3'; then exit 0; fi
  sleep 2
done
echo 'YARN workers did not register' >&2; exit 1
