#!/bin/sh
# Resolve the connector and its SDK from the runtime's own Hadoop version.
set -eu
home=${HADOOP_HOME:-/opt/hadoop}
version=$("$home/bin/hadoop" version | awk '/^Hadoop / {print $2; exit}')
test -n "$version"
dest="$home/share/hadoop/common/lib"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cat > "$work/pom.xml" <<POM
<project xmlns="http://maven.apache.org/POM/4.0.0"><modelVersion>4.0.0</modelVersion><groupId>lab</groupId><artifactId>s3a</artifactId><version>1</version><dependencies><dependency><groupId>org.apache.hadoop</groupId><artifactId>hadoop-aws</artifactId><version>$version</version></dependency></dependencies></project>
POM
/opt/maven/bin/mvn -B -q -f "$work/pom.xml" org.apache.maven.plugins:maven-dependency-plugin:3.8.1:copy-dependencies -DincludeArtifactIds=hadoop-aws,bundle,aws-java-sdk-bundle -DoutputDirectory="$work/jars"
test -f "$work/jars/hadoop-aws-$version.jar"
ls "$work/jars/"*bundle*.jar >/dev/null
cp "$work/jars/"*.jar "$dest/"
