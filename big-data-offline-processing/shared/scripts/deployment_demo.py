"""Same small computation in every Spark deployment mode."""
import argparse
import json
import os
import socket
from pyspark.sql import SparkSession


def inspect_partition(index, values):
    return iter([dict(partition=index, host=socket.gethostname(),
                      python_pid=os.getpid(), values=list(values))])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output')
    args = parser.parse_args()
    spark = SparkSession.builder.appName('Deployment modes demo').getOrCreate()
    try:
        sc = spark.sparkContext
        rows = sc.parallelize(range(1, 13), 4).mapPartitionsWithIndex(inspect_partition).collect()
        assert sorted(v for row in rows for v in row['values']) == list(range(1, 13))
        result = dict(master=sc.master, deploy_mode=sc.getConf().get('spark.submit.deployMode', 'client'),
                      application_id=sc.applicationId, driver_host=socket.gethostname(),
                      driver_python_pid=os.getpid(), partitions=rows,
                      total=sum(sum(row['values']) for row in rows))
        payload = json.dumps(result)
        print('DEPLOYMENT_RESULT=' + payload, flush=True)
        if args.output:
            sc.parallelize([payload], 1).saveAsTextFile(args.output)
    finally:
        spark.stop()


if __name__ == '__main__':
    main()
