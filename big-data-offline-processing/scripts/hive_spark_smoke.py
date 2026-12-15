"""Bidirectional catalog/data interoperability; real integration test, not a simulation."""
import json
from pathlib import Path
from scripts.hive_client import connect, query, run_file
from scripts.spark_session import session

HIVE_TABLE = "ftgo.hive_shared_orders"
SPARK_TABLE = "ftgo.spark_shared_orders"
SPARK_PATH = "hdfs://namenode:8020/curated/spark-shared-orders"
SCHEMA = """order_id BIGINT, restaurant_id INT, customer_id INT, order_date STRING,
amount_cents BIGINT, status STRING, delivery_minutes INT"""

def summary_sql(table):
    return (f"SELECT COUNT(*) AS n, SUM(CASE WHEN status = 'DELIVERED' "
            f"THEN amount_cents ELSE 0 END) AS revenue_cents FROM {table}")

def prepare_hive(conn):
    run_file('/workspace/hive/sql/01-tables.sql', conn)
    run_file('/workspace/hive/sql/03-shared-catalog.sql', conn)

def expected():
    manifest = json.loads(Path('/workspace/datasets/manifest.json').read_text())
    return manifest['rows'], manifest['delivered_revenue_cents']

def spark_create(spark):
    # Write compatible Parquet files and register a Hive-format external table via HMS.
    # This dedicated lab path may be overwritten on repeat runs.
    spark.table(HIVE_TABLE).write.mode('overwrite').parquet(SPARK_PATH)
    spark.sql(f"CREATE EXTERNAL TABLE IF NOT EXISTS {SPARK_TABLE} ({SCHEMA}) "
              f"STORED AS PARQUET LOCATION '{SPARK_PATH}' "
              "TBLPROPERTIES ('transactional'='false', 'external.table.purge'='false')")
    spark.catalog.refreshTable(SPARK_TABLE)

def main():
    conn = connect()
    spark = None
    try:
        prepare_hive(conn)
        spark = session('Hive and Spark shared catalog', hive=True)
        assert spark.conf.get('spark.sql.catalogImplementation') == 'hive'
        assert spark.conf.get('spark.sql.hive.metastore.version') == '4.1.0'
        assert tuple(spark.sql(summary_sql(HIVE_TABLE)).first()) == expected()
        spark_create(spark)
        assert tuple(query(summary_sql(SPARK_TABLE), conn)[1][0]) == expected()
        assert tuple(spark.sql(summary_sql(SPARK_TABLE)).first()) == expected()
        print('Shared Hive Metastore interoperability OK: both directions, exact totals')
    finally:
        if spark is not None:
            spark.stop()
        conn.close()

if __name__ == '__main__':
    main()
