from datetime import date
from collections import Counter

def generate(n):
    for i in range(n):
        yield {'type':'order','order_id':f'O{i:05}','restaurant':{'id':f'R{i%3}','name':f'Restaurant {i%3}'},'customer_id':f'C{i%10}','day':f'2026-01-{i%5+1:02}','amount_cents':1000+100*(i%7),'delivery_minutes':15+i%40,'source':'FTGO'}
    yield {'type':'order','order_id':'invalid','amount_cents':-1}
    if n:yield next(generate(1))
    yield {'type':'system_log','message':'kitchen healthy'}

def transform(records):
    rows={};quality=Counter()
    for r in records:
        if r.get('type')!='order':quality['non_order']+=1;continue
        try:
            vals=(r['order_id'],r['restaurant']['id'],r['restaurant']['name'],r['customer_id'],date.fromisoformat(r['day']),r['amount_cents'],r['delivery_minutes'])
            if any(not isinstance(x,str) or not x for x in vals[:4]):raise ValueError()
            if any(type(x) is not int or x<0 for x in vals[5:]):raise ValueError()
        except (KeyError,ValueError,TypeError):quality['invalid']+=1;continue
        if vals[0] in rows:quality['duplicate']+=1;continue
        rows[vals[0]]=vals;quality['accepted']+=1
    return list(rows.values()),dict(quality)
