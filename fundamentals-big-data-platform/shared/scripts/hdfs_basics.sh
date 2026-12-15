#!/bin/bash
# Executed inside the NameNode container, using the native Hadoop client.
set -euo pipefail
HDFS=/opt/hadoop/bin/hdfs
ROOT=/lab/ch7-hdfs-basics
FILE=$ROOT/blocks.bin
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

payload() {
    # Exactly 3 MiB + 256 KiB; independent of the FTGO dataset size.
    dd if=/dev/zero of="$1" bs=262144 count=13 status=none
    # Distinct markers make the logical blocks distinguishable in a byte comparison.
    local i
    for i in 0 1 2 3; do
        printf 'Logical block %s\n' "$i" | dd of="$1" bs=1 seek="$((i * 1048576))" conv=notrunc status=none
    done
}

inspect() {
    "$HDFS" dfs -ls "$ROOT"
    "$HDFS" dfs -stat 'bytes=%b block_size=%o target_replication=%r' "$FILE"
    "$HDFS" dfs -du -v "$FILE"
    "$HDFS" fsck "$FILE" -files -blocks -locations
}

verify() {
    local stats
    stats=$("$HDFS" dfs -stat '%b %o %r' "$FILE")
    case "$stats" in
        '3407872 1048576 2'|'3407872 1048576 3') ;;
        *) echo "Unexpected file metadata: $stats" >&2; exit 1 ;;
    esac
    payload "$TMP/expected.bin"
    timeout 180 "$HDFS" dfs -get "$FILE" "$TMP/download.bin"
    cmp "$TMP/expected.bin" "$TMP/download.bin"
    printf 'big data big\ndata cloud\ncloud data data\n' > "$TMP/expected.txt"
    timeout 180 "$HDFS" dfs -cat "$ROOT/sample.txt" > "$TMP/download.txt"
    cmp "$TMP/expected.txt" "$TMP/download.txt"
    echo 'PASS: HDFS file metadata and downloaded bytes match the original payloads.'
}

case "${1:-}" in
    prepare)
        printf 'big data big\ndata cloud\ncloud data data\n' > "$TMP/sample.txt"
        payload "$TMP/blocks.bin"
        "$HDFS" dfs -mkdir -p "$ROOT"
        "$HDFS" dfs -Ddfs.replication=2 -put -f "$TMP/sample.txt" "$ROOT/sample.txt"
        "$HDFS" dfs -Ddfs.replication=2 -Ddfs.blocksize=1048576 -put -f "$TMP/blocks.bin" "$FILE"
        timeout 240 "$HDFS" dfs -setrep -w 2 "$FILE"
        "$HDFS" dfs -cat "$ROOT/sample.txt"
        inspect
        verify
        ;;
    inspect) inspect ;;
    verify) verify ;;
    replicate)
        case "${2:-}" in 2|3) ;; *) echo 'Choose REPLICAS=2 or 3' >&2; exit 2 ;; esac
        timeout 240 "$HDFS" dfs -setrep -w "$2" "$FILE"
        inspect
        ;;
    cleanup) "$HDFS" dfs -rm -r -f "$ROOT" ;;
    *) echo 'Usage: hdfs_basics.sh prepare|inspect|verify|replicate 2|3|cleanup' >&2; exit 2 ;;
esac
