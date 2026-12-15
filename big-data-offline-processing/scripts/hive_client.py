import time
from pyhive import hive
from thrift.transport.TTransport import TTransportException

def connect():
    for _ in range(60):
        try:return hive.Connection(host='hiveserver2',port=10000,username='hive',auth='NOSASL',database='default')
        except (TTransportException,OSError):time.sleep(2)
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
