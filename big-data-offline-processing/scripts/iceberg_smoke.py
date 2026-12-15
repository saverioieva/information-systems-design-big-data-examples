from scripts.spark_session import session

def main():
    spark=session('Iceberg smoke',iceberg=True)
    try:
        spark.sql('CREATE NAMESPACE IF NOT EXISTS lake.ftgo')
        spark.sql('DROP TABLE IF EXISTS lake.ftgo.smoke PURGE')
        spark.sql('CREATE TABLE lake.ftgo.smoke (id INT, amount BIGINT) USING iceberg')
        spark.sql('INSERT INTO lake.ftgo.smoke VALUES (1,100),(2,200)')
        snapshot=spark.sql('SELECT snapshot_id FROM lake.ftgo.smoke.snapshots ORDER BY committed_at DESC LIMIT 1').first()[0]
        spark.sql('UPDATE lake.ftgo.smoke SET amount=300 WHERE id=2')
        assert spark.sql('SELECT SUM(amount) FROM lake.ftgo.smoke').first()[0]==400
        assert spark.sql(f'SELECT SUM(amount) FROM lake.ftgo.smoke VERSION AS OF {snapshot}').first()[0]==300
        print('Iceberg snapshot smoke OK')
    finally:spark.stop()
if __name__=='__main__':main()
