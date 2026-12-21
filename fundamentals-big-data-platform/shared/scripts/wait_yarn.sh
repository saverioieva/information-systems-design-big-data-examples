#!/bin/bash
set -euo pipefail
for i in $(seq 1 60); do
  if timeout 8 /opt/hadoop/bin/yarn node -list -states RUNNING 2>/dev/null | grep -Eq 'Total Nodes:[[:space:]]*3[[:space:]]*$'; then
    echo 'YARN reports three running NodeManagers.'
    exit 0
  fi
  sleep 2
done
echo 'YARN workers did not register; inspect ResourceManager and DataNode logs.' >&2
exit 1
