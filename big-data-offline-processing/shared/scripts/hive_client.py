import time
from pyhive import hive
from thrift.transport.TTransport import TTransportException

def connect():
    for _ in range(60):
        try:
            conn = hive.Connection(host='hiveserver2',port=10000,username='hive',auth='NOSASL',database='default')
        except (TTransportException,OSError):
            time.sleep(2)
            continue
        # CSV header rows can be included in metadata-only COUNT(*) results.
        # Force query execution for accurate lab validation across storage formats.
        try:
            query('SET hive.compute.query.using.stats=false', conn)
        except Exception:
            conn.close()
            raise
        return conn
    raise RuntimeError('HiveServer2 not ready; inspect hiveserver2 logs')
def query(sql,conn):
    cur=conn.cursor()
    try:
        cur.execute(sql)
        if cur.description:return [d[0].split('.')[-1] for d in cur.description],cur.fetchall()
        return [],[]
    finally:cur.close()
def run_file(path,conn):
    from pathlib import Path
    # The provided SQL files use one statement per semicolon; no embedded semicolons.
    for stmt in Path(path).read_text().split(';'):
        if stmt.strip():query(stmt,conn)
if __name__=='__main__':
    c=connect();print(query('SELECT 1',c));c.close()
