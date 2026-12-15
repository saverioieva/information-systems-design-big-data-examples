#!/bin/bash
# Wait for the NameNode's view of live DataNodes, not just container status.
set -euo pipefail
case "${1:-}" in 2|3) ;; *) exit 2 ;; esac
for i in $(seq 1 60); do
    if timeout 15 /opt/hadoop/bin/hdfs dfsadmin -report -live 2>/dev/null | grep -Eq "Live datanodes \\($1\\)"; then
        echo "NameNode reports $1 live DataNodes."
        exit 0
    fi
    sleep 3
done
echo "Timed out waiting for $1 live DataNodes; inspect dfsadmin -report and container logs." >&2
exit 1
