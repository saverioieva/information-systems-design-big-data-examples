import json,sys,shutil
from pathlib import Path
import psycopg
from app.model import generate,transform
from app.console import format_table
ROOT=Path('/data');STAGED=ROOT/'staged.jsonl';RAW=ROOT/'raw'/'orders.jsonl'
def records(path):
    with path.open() as f:
        for line in f: yield json.loads(line)
def db():return psycopg.connect('host=postgres dbname=analytics user=lab password=lab')
def etl():
    rows,quality=transform(records(RAW))
    with db() as c:
        with c.cursor() as cur:
            cur.execute('TRUNCATE warehouse.orders, warehouse.quality')
            cur.executemany('INSERT INTO warehouse.orders VALUES (%s,%s,%s,%s,%s,%s,%s)',rows)
            cur.executemany('INSERT INTO warehouse.quality VALUES (%s,%s)',quality.items())
    print('Committed snapshot:',quality)
def show(q):
    with db() as c:
        cur=c.execute(q)
        print(format_table([x.name for x in cur.description], cur.fetchall()))
a=sys.argv[1]
if a=='generate':
    n=int(sys.argv[2]);assert 0<n<=100000
    STAGED.write_text(''.join(json.dumps(r)+'\n' for r in generate(n)));print('Staged',n,'orders + test records')
elif a=='ingest':
    RAW.parent.mkdir(exist_ok=True);shutil.copyfile(STAGED,RAW);print('Copied source snapshot without transformation')
elif a=='inspect-raw':
    from itertools import islice
    with RAW.open() as f:
        print(''.join(islice(f,10)),end='')
    print('records:',sum(1 for _ in records(RAW)))
elif a in ('etl','rebuild'):etl()
elif a=='quality-report':show('SELECT * FROM warehouse.quality ORDER BY reason')
elif a=='query-warehouse':show('SELECT * FROM warehouse.orders ORDER BY order_id LIMIT 10')
elif a=='query-marts':
    print('Sales mart:');show('SELECT * FROM marts.sales ORDER BY day, restaurant_name')
    print('Delivery mart:');show('SELECT * FROM marts.delivery ORDER BY restaurant_name')

elif a in ('smoke','verify'):
    expected=100 if a=='smoke' else int(sys.argv[2])
    with db() as c:
        q=dict(c.execute('SELECT reason,total FROM warehouse.quality').fetchall())
        assert q=={'accepted':expected,'invalid':1,'duplicate':1,'non_order':1},q
        assert c.execute('SELECT count(*) FROM warehouse.orders').fetchone()[0]==expected
        assert c.execute('SELECT sum(orders) FROM marts.sales').fetchone()[0]==expected
        assert c.execute('SELECT sum(deliveries) FROM marts.delivery').fetchone()[0]==expected
    print('PASS: warehouse and mart counts')
