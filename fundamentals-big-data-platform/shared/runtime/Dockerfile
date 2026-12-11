FROM python:3.11-slim-bookworm
ENV JAVA_HOME=/opt/java SPARK_HOME=/usr/local/lib/python3.11/site-packages/pyspark PYSPARK_PYTHON=/usr/local/bin/python PYTHONPATH=/workspace
RUN apt-get update && apt-get install -y --no-install-recommends openjdk-17-jre-headless curl ca-certificates procps && \
    ln -s "$(dirname $(dirname $(readlink -f $(command -v java))))" /opt/java && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
# Spark 3.5.8 ships Hadoop client 3.3.4; fail the build if it changes.
RUN test -f "$SPARK_HOME/jars/hadoop-client-api-3.3.4.jar" && \
    curl -fsSL --retry 4 https://repo.maven.apache.org/maven2/org/apache/hadoop/hadoop-aws/3.3.4/hadoop-aws-3.3.4.jar -o "$SPARK_HOME/jars/hadoop-aws-3.3.4.jar" && \
    curl -fsSL --retry 4 https://repo.maven.apache.org/maven2/com/amazonaws/aws-java-sdk-bundle/1.12.262/aws-java-sdk-bundle-1.12.262.jar -o "$SPARK_HOME/jars/aws-java-sdk-bundle-1.12.262.jar"
ENV PATH=$SPARK_HOME/bin:$PATH
WORKDIR /workspace
