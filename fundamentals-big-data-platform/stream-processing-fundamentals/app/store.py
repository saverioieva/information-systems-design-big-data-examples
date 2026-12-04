import psycopg
from psycopg.rows import dict_row
from app.model import assignments,late,LATENESS,COUNT_SIZE

def db():return psycopg.connect('host=postgres dbname=streams user=lab password=lab',row_factory=dict_row)
def apply(event):
    run=event['run_id'];eid=event['event_id'];ts=event['event_ts'];amount=event['amount_cents']
    if type(ts) is not int or ts<0 or type(amount) is not int or amount<0:raise ValueError('bad event')
    with db() as c:
        c.execute('INSERT INTO runs(run_id) VALUES (%s) ON CONFLICT DO NOTHING',(run,))
        state=c.execute('SELECT * FROM runs WHERE run_id=%s FOR UPDATE',(run,)).fetchone()
        if c.execute('SELECT 1 FROM events WHERE run_id=%s AND event_id=%s',(run,eid)).fetchone():return 'duplicate'
        is_late=late(ts,state['max_ts']);c.execute('INSERT INTO events(run_id,event_id,event_ts,amount_cents,late) VALUES (%s,%s,%s,%s,%s)',(run,eid,ts,amount,is_late))
        if is_late:return 'late'
        seq=state['accepted']+1
        c.execute('UPDATE runs SET max_ts=%s,accepted=%s WHERE run_id=%s',(max(ts,state['max_ts']) if state['max_ts'] is not None else ts,seq,run))
        for kind,s,e in assignments(ts,seq):
            c.execute('INSERT INTO windows VALUES (%s,%s,%s,%s,1,%s) ON CONFLICT(run_id,kind,start_at) DO UPDATE SET orders=windows.orders+1,revenue_cents=windows.revenue_cents+EXCLUDED.revenue_cents',(run,kind,s,e,amount))
        return 'accepted'
def inspect(run):
    with db() as c:
        # Read all counters, events and windows from the same committed snapshot.
        c.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        st=c.execute('SELECT * FROM runs WHERE run_id=%s',(run,)).fetchone()
        if not st:return {'run_id':run,'status':'no events yet'}
        wm=st['max_ts']-LATENESS if st['max_ts'] is not None else None
        events=c.execute('SELECT * FROM events WHERE run_id=%s ORDER BY processing_ts,event_id',(run,)).fetchall()
        for e in events:e['processing_ts']=e['processing_ts'].isoformat()
        wins=c.execute('SELECT * FROM windows WHERE run_id=%s ORDER BY kind,start_at',(run,)).fetchall()
        for w in wins:
            w['closed']=w['orders']==COUNT_SIZE if w['kind']=='count' else wm is not None and w['end_at']<=wm
            w['alert']=w['kind']=='tumbling' and w['revenue_cents']>=4000
        return {'run':st,'watermark':wm,'events':events,'windows':wins}
