#!/bin/bash
# Hadoop resolves its own hostname while initializing HTTP authentication.
set -euo pipefail
name=$(hostname)
for i in $(seq 1 30); do
    if timeout 2 getent ahostsv4 "$name" >/dev/null; then
        exit 0
    fi
    sleep 1
done
echo "Cannot resolve local hostname $name; inspect Docker networking." >&2
exit 1
