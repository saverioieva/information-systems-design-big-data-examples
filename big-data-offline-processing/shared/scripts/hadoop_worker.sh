#!/bin/bash
# Same logical host for block storage and YARN tasks. If either daemon dies, fail the container.
set -euo pipefail
mkdir -p /data/blocks
# Give each DataNode a distinct advertised HTTP port for browser redirects.
case "$(hostname)" in
    datanode1) http_port=19864 ;;
    datanode2) http_port=19865 ;;
    datanode3) http_port=19866 ;;
    *) echo "Unexpected DataNode hostname" >&2; exit 1 ;;
esac
worker_conf=$(mktemp -d)
cp -R "${HADOOP_CONF_DIR:-/conf}/." "$worker_conf/"
sed -i "s|</configuration>|<property><name>dfs.datanode.http.address</name><value>0.0.0.0:$http_port</value></property></configuration>|" "$worker_conf/hdfs-site.xml"
export HADOOP_CONF_DIR="$worker_conf"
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
