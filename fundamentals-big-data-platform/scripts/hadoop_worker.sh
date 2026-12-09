#!/bin/bash
# Same logical host for block storage and YARN tasks. If either daemon dies, fail the container.
set -euo pipefail
mkdir -p /data/blocks
if [[ "${ENABLE_YARN:-true}" != true ]]; then
    exec /opt/hadoop/bin/hdfs datanode
fi
/opt/hadoop/bin/hdfs datanode & dn=$!
/opt/hadoop/bin/yarn nodemanager & nm=$!
cleanup() { kill "$dn" "$nm" 2>/dev/null || true; wait "$dn" "$nm" 2>/dev/null || true; }
trap cleanup EXIT
trap 'exit 143' TERM INT
wait -n "$dn" "$nm"
exit 1
