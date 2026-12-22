# syntax=docker/dockerfile:1
FROM maven:3.9.9-eclipse-temurin-17 AS maven
FROM apache/hadoop:3.5.0
USER root
RUN --mount=from=maven,source=/usr/share/maven,target=/opt/maven,ro \
    --mount=type=bind,source=hadoop/install-s3a.sh,target=/tmp/install-s3a.sh,ro \
    sh /tmp/install-s3a.sh && rm -rf /root/.m2

# Match the PySpark driver's Python minor version on YARN NodeManagers.
COPY --from=ghcr.io/astral-sh/uv:0.9.21 /uv /usr/local/bin/uv
ENV UV_PYTHON_INSTALL_DIR=/opt/lab-python/versions
RUN uv python install 3.11 && mkdir -p /opt/lab-python/bin && \
    ln -s "$(uv python find --managed-python 3.11)" /opt/lab-python/bin/python3.11 && \
    /opt/lab-python/bin/python3.11 --version

# YARN executors and the cluster-mode driver need the Python Spark runtime.
RUN uv pip install --break-system-packages --python /opt/lab-python/bin/python3.11 pyspark==4.1.0 && \
    /opt/lab-python/bin/python3.11 -c "import pyspark, pyspark.daemon, py4j; assert pyspark.__version__ == '4.1.0'"
