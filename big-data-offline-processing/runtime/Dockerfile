FROM python:3.11-slim-bookworm
ENV JAVA_HOME=/opt/java SPARK_HOME=/usr/local/lib/python3.11/site-packages/pyspark PYSPARK_PYTHON=/usr/local/bin/python PYTHONPATH=/workspace
RUN apt-get update && apt-get install -y --no-install-recommends openjdk-17-jre-headless curl ca-certificates procps && \
    ln -s "$(dirname $(dirname $(readlink -f $(command -v java))))" /opt/java && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
# Spark 4.1.0 ships Hadoop client 3.4.2; fail the build if it changes.
RUN test -f "$SPARK_HOME/jars/hadoop-client-api-3.4.2.jar" && \
    curl -fsSL --retry 4 https://repo.maven.apache.org/maven2/org/apache/hadoop/hadoop-aws/3.4.2/hadoop-aws-3.4.2.jar -o "$SPARK_HOME/jars/hadoop-aws-3.4.2.jar" && \
    curl -fsSL --retry 4 https://repo.maven.apache.org/maven2/software/amazon/awssdk/bundle/2.29.52/bundle-2.29.52.jar -o "$SPARK_HOME/jars/aws-sdk-v2-bundle-2.29.52.jar"
ENV PATH=$SPARK_HOME/bin:$PATH
WORKDIR /workspace

# Optional Iceberg JDBC catalog + HadoopFileIO (reuse the existing S3A client).
RUN curl -fsSL --retry 4 https://repo.maven.apache.org/maven2/org/apache/iceberg/iceberg-spark-runtime-4.1_2.13/1.12.0/iceberg-spark-runtime-4.1_2.13-1.12.0.jar -o "$SPARK_HOME/jars/iceberg-spark-runtime.jar" && \
    curl -fsSL --retry 4 https://repo.maven.apache.org/maven2/org/postgresql/postgresql/42.7.5/postgresql-42.7.5.jar -o "$SPARK_HOME/jars/postgresql.jar"
