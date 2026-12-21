# Advanced exercise: HDFS write protocol

Start with `make hdfs-up` from the [Hadoop lab](README.md).

#### Observe the HDFS write protocol

Open a new shell in the NameNode container from the lab directory:

```bash
docker compose -f ../shared/docker-compose.yml --profile hadoop exec namenode bash
```

Run all the following commands in the same container shell. Create a fresh temporary directory and a 3 MiB test file:

```bash
export PATH=/opt/hadoop/bin:$PATH
work=$(mktemp -d)
dd if=/dev/zero of="$work/trace.bin" bs=1M count=3
hdfs dfs -mkdir -p /lab/ch7-hdfs-basics/manual
```

**Enable client logging.** The lab mounts its Hadoop configuration at `/conf` in read-only mode. Copy the active configuration and the original Hadoop logging configuration into a temporary directory. This preserves the cluster settings without changing the running services.

```bash
mkdir -p "$work/conf"
cp -a "$HADOOP_CONF_DIR/." "$work/conf/"
cp /opt/hadoop/etc/hadoop/log4j.properties "$work/conf/"

cat >> "$work/conf/log4j.properties" <<'EOF'

log4j.logger.org.apache.hadoop.hdfs.DataStreamer=TRACE
log4j.logger.org.apache.hadoop.hdfs.DFSOutputStream=TRACE
log4j.logger.org.apache.hadoop.hdfs.DFSClient=DEBUG
EOF
```

**Upload the file.** Use 1 MiB blocks and replication factor 2. Save the detailed client log instead of printing every packet event to the terminal. The temporary configuration applies only to this command.

```bash
HADOOP_CONF_DIR="$work/conf" \
HADOOP_ROOT_LOGGER=INFO,console \
hdfs dfs \
    -Ddfs.blocksize=1048576 -Ddfs.replication=2 \
    -put -f "$work/trace.bin" /lab/ch7-hdfs-basics/manual/trace.bin \
    > "$work/hdfs-write.log" 2>&1
```

Check the exit status immediately (`echo $?` should print `0`). If the upload fails, inspect the log with `cat "$work/hdfs-write.log"` before continuing.

**1. Observe block allocation and pipeline setup.**

```bash
grep -E 'Allocating new block|pipeline =|Closing old block' \
    "$work/hdfs-write.log"
```

For each block, identify the allocation request, the ordered list of DataNodes in the write pipeline, the block ID and the closing event. The pipeline can differ between blocks of the same file.

**2. Observe packet acknowledgements.**

```bash
grep 'reply: SUCCESS' "$work/hdfs-write.log" | head -n 5
```

The `seqno` identifies the packet. Two `reply: SUCCESS` entries in one acknowledgement indicate successful responses from both DataNodes in the pipeline. These are HDFS application-level acknowledgements, not TCP ACKs. Blocks are transferred in packets containing data and checksums, which explains the large number of messages in the full log.

The client requests block locations from the NameNode and sends packets to the first DataNode. That DataNode forwards packets to the next replica, and acknowledgements travel back along the pipeline. File bytes do not pass through the NameNode daemon.

**3. Verify final block placement.**

```bash
HADOOP_CONF_DIR="$work/conf" \
hdfs fsck /lab/ch7-hdfs-basics/manual/trace.bin -files -blocks -locations
```

Expect three logical blocks and six replicas in a healthy cluster. Compare the block IDs and DataNode locations with the client log. Inspect `trace.bin` in the [NameNode filesystem browser](http://localhost:9870/explorer.html#/lab/ch7-hdfs-basics/manual). The browser and `fsck` show final metadata, not a live packet trace.

Optionally, in a second terminal on the host, from the lab directory, follow the DataNode logs while repeating the upload:

```bash
docker compose -f ../shared/docker-compose.yml --profile hadoop \
    logs -f datanode1 datanode2 datanode3
```

Stop following the logs with Ctrl+C. Default worker logging may show block-level events rather than individual packets.

When finished, remove the demonstration file and temporary local directory:

```bash
hdfs dfs -rm /lab/ch7-hdfs-basics/manual/trace.bin
hdfs dfs -rmdir /lab/ch7-hdfs-basics/manual
rm -rf "${work:?}"
exit
```
