# syntax=docker/dockerfile:1
FROM maven:3.9.9-eclipse-temurin-17 AS maven
FROM apache/hive:4.1.0
USER root
ADD https://repo.maven.apache.org/maven2/org/postgresql/postgresql/42.7.5/postgresql-42.7.5.jar /opt/hive/lib/postgresql.jar
RUN chmod 644 /opt/hive/lib/postgresql.jar
# Resolve against Hive's own Hadoop distribution, not the Spark client.
RUN --mount=from=maven,source=/usr/share/maven,target=/opt/maven,ro \
    --mount=type=bind,source=hadoop/install-s3a.sh,target=/tmp/install-s3a.sh,ro \
    sh /tmp/install-s3a.sh && rm -rf /root/.m2
USER hive
