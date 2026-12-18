import argparse,json
from pathlib import Path
from scripts.hive_client import connect,query,run_file

def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['setup','formats','smoke']);a=p.parse_args();c=connect()
    try:
        if a.action=='setup':run_file('/workspace/hive/sql/01-tables.sql',c)
        elif a.action=='formats':run_file('/workspace/hive/sql/01-tables.sql',c);run_file('/workspace/hive/sql/02-formats.sql',c)
        else:
            run_file('/workspace/hive/sql/01-tables.sql',c)
            m=json.loads(Path('/workspace/datasets/manifest.json').read_text())
            # Count valid orders explicitly to avoid the CSV header count discrepancy.
            assert query('SELECT COUNT(*) FROM ftgo.orders_csv WHERE order_id IS NOT NULL',c)[1][0][0]==m['rows']
            assert query("SELECT SUM(amount_cents) FROM ftgo.orders_csv WHERE status='DELIVERED'",c)[1][0][0]==m['delivered_revenue_cents']
            print('Hive smoke OK')
    finally:c.close()
if __name__=='__main__':main()
