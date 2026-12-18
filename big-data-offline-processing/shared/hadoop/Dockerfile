# syntax=docker/dockerfile:1
FROM maven:3.9.9-eclipse-temurin-17 AS maven
FROM apache/hadoop:3.5.0
USER root
RUN --mount=from=maven,source=/usr/share/maven,target=/opt/maven,ro \
    --mount=type=bind,source=hadoop/install-s3a.sh,target=/tmp/install-s3a.sh,ro \
    sh /tmp/install-s3a.sh && rm -rf /root/.m2
