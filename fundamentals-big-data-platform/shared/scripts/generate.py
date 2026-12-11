"""Deterministic, headered FTGO CSV files; all monetary values are integer cents."""
import argparse, csv, json, random
from pathlib import Path
from datetime import date, timedelta

def generate(root, count=20000, seed=42, parts=4):
    if count < 1 or parts < 1: raise ValueError('count and parts must be positive')
    root = Path(root); root.mkdir(parents=True, exist_ok=True)
    orders = root/'orders'; orders.mkdir(exist_ok=True)
    for p in orders.glob('part-*.csv'): p.unlink()
    rng = random.Random(seed)
    fields = ['order_id','restaurant_id','customer_id','order_date','amount_cents','status','delivery_minutes']
    totals = {'rows':count,'delivered':0,'delivered_revenue_cents':0,'seed':seed,'by_date':{}}
    for part in range(parts):
        with (orders/f'part-{part:03d}.csv').open('w',newline='') as f:
            w=csv.writer(f); w.writerow(fields)
            for i in range(count*part//parts,count*(part+1)//parts):
                rid=rng.randrange(1,51); cid=rng.randrange(1,1001); day=str(date(2026,1,1)+timedelta(days=i%30)); amount=rng.randrange(500,10001); status=rng.choices(['DELIVERED','CANCELLED'],[9,1])[0]; mins=rng.randrange(10,91) if status=='DELIVERED' else 0
                w.writerow([i+1,rid,cid,day,amount,status,mins])
                totals['by_date'][day]=totals['by_date'].get(day,0)+1
                if status=='DELIVERED': totals['delivered']+=1;totals['delivered_revenue_cents']+=amount
    with (root/'restaurants.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['restaurant_id','restaurant_name','city']);w.writerows((i,f'Restaurant {i:02d}', ['Bari','Lecce','Taranto'][i%3]) for i in range(1,51))
    (root/'documents.txt').write_text('big data big\ndata cloud\ncloud data data\n')
    (root/'events.log').write_text('INFO order_created\nERROR payment_failed\nINFO order_delivered\nWARN late_delivery\nERROR payment_failed\n')
    (root/'manifest.json').write_text(json.dumps(totals,indent=2)+'\n')
    return totals
def format_manifest(totals):
    """Display daily counts in short rows without changing the JSON payload."""
    summary = json.dumps({k: v for k, v in totals.items() if k != 'by_date'}, indent=2)
    days = [json.dumps(k) + ': ' + json.dumps(v) for k, v in totals['by_date'].items()]
    if not days:
        return summary[:-2] + ',\n  "by_date": {}\n}'
    rows = ['    ' + ', '.join(days[i:i+3]) for i in range(0, len(days), 3)]
    return summary[:-2] + ',\n  "by_date": {\n' + ',\n'.join(rows) + '\n  }\n}'

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--count',type=int,default=20000);p.add_argument('--root',default='/workspace/datasets');p.add_argument('--seed',type=int,default=42);a=p.parse_args()
    totals=generate(a.root,a.count,a.seed)
    print(format_manifest(totals))
