"""Generate schematic dashboard previews from the reference dataset, not UI screenshots.
Run from the lab root: python -m docs.build_dashboard_preview
"""
from collections import defaultdict
from html import escape
from pathlib import Path
from app.model import generate, transform

rows, _ = transform(generate(20000, 'olap'))
revenue = sum(r[5] for r in rows)
by_cuisine = defaultdict(int)
pivot = defaultdict(int)
daily = defaultdict(lambda: [0, 0, 0])
delivery = defaultdict(lambda: [0, 0])
for r in rows:
    by_cuisine[r[7]] += r[5]
    pivot[r[7],r[2],r[8]] += r[5]
    d = daily[r[4],r[2]]
    d[0] += 1; d[1] += r[5]; d[2] += r[6]
    d = delivery[r[2]]
    d[0] += 1; d[1] += r[6]
segments = sorted({r[8] for r in rows})


def start(title, subtitle):
    global svg
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="710" viewBox="0 0 1080 710" role="img" aria-labelledby="title">',
           f'<title id="title">{escape(title)} — schematic reference</title>',
           '<rect width="1080" height="710" rx="12" fill="#f2f5f8"/>', '<g font-family="Arial, Helvetica, sans-serif">']
    text(24,36,title,26,'#254d73','bold')
    text(24,59,subtitle,14,'#566b7d')


def text(x,y,label,size=15,fill='#26394b',weight='normal',anchor='start'):
    svg.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" font-weight="{weight}" text-anchor="{anchor}">{escape(str(label))}</text>')


def box(x,y,w,h,fill='#ffffff',stroke='#d5dfe8',radius=8):
    svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{fill}" stroke="{stroke}"/>')


def kpi(x,y,w,title,value,source):
    box(x,y,w,106)
    text(x+16,y+25,title,15,'#566b7d','bold')
    text(x+16,y+65,value,30,'#254d73','bold')
    text(x+16,y+90,source,12,'#566b7d')


def table(x,y,w,title,headers,values,widths,footer):
    h=64+len(values)*26+28
    box(x,y,w,h)
    text(x+14,y+24,title,16,'#254d73','bold')
    box(x+10,y+34,w-20,28,'#e8eef4','#e8eef4',3)
    positions=[x+20]
    for dx in widths[:-1]: positions.append(positions[-1]+dx)
    for xp,v in zip(positions,headers): text(xp,y+53,v,12,'#254d73','bold')
    for i,row in enumerate(values):
        yy=y+64+i*26
        if i%2==0: box(x+10,yy,w-20,25,'#f7f9fb','#f7f9fb',0)
        for xp,v in zip(positions,row): text(xp,yy+17,v,12)
    text(x+14,y+h-10,footer,12,'#566b7d')


def finish(filename):
    text(24,692,'Reference values from the default synthetic snapshot; schematic only, not a Superset screenshot.',13,'#566b7d')
    svg.extend(['</g>','</svg>'])
    Path(__file__).with_name(filename).write_text('\n'.join(svg)+'\n',encoding='utf-8')

start('FTGO Multidimensional Analysis','warehouse.orders | detailed grain: one row per order | Jan–Mar 2026')
for x,w,label in [(24,246,'Day: all'),(286,246,'Cuisine: all'),(548,246,'Segment: all'),(810,246,'Restaurant: all')]:
    box(x,78,w,32,'#e8eef4','#d5dfe8',5); text(x+12,99,label,13)
kpi(24,124,508,'Total orders',f'{len(rows):,}','COUNT(*)')
kpi(548,124,508,'Revenue (cents)',f'{revenue:,}','SUM(amount_cents)')
box(24,244,360,198)
text(39,268,'Revenue by cuisine',16,'#254d73','bold')
for i,(c,v) in enumerate(sorted(by_cuisine.items())):
    y=289+i*46
    text(39,y,c,12); text(368,y,f'{v:,}',12,anchor='end')
    box(39,y+6,310*v/max(by_cuisine.values()),11,'#729cc1','#729cc1',2)
values=[]
for c in sorted(by_cuisine):
    vals=[sum(v for (c2,r,s),v in pivot.items() if c2==c and s==seg) for seg in segments]
    values.append((c,*[f'{v:,}' for v in vals],f'{sum(vals):,}'))
values.append(('Total',*[f'{sum(v for (c,r,s),v in pivot.items() if s==seg):,}' for seg in segments],f'{revenue:,}'))
table(400,244,656,'Revenue pivot: cuisine × segment',['Cuisine',*segments,'Total (¢)'],values,[180,150,150,130],'Collapsed cuisine subtotal example; pivot also includes restaurant rows.')
table(24,458,1032,'Daily sales by restaurant',['Day','Restaurant','Orders','Revenue (¢)','Mean minutes'],[(d,r,n,f'{a:,}',f'{m/n:.1f}') for (d,r),(n,a,m) in sorted(daily.items())[:4]],[180,275,145,185,170],f'{len(daily):,} daily groups in the full breakdown; first four shown.')
finish('ftgo-dashboard-preview.svg')

start('FTGO Business Reporting','marts.sales + marts.delivery | reporting at predefined grains | Jan–Mar 2026')
box(24,78,420,32,'#e8eef4','#d5dfe8',5); text(36,99,'Day: all (Sales only)',13)
kpi(24,124,333,'Sales orders',f'{sum(n for n,a,m in daily.values()):,}','SUM(orders) from marts.sales')
kpi(373,124,334,'Sales revenue (cents)',f'{sum(a for n,a,m in daily.values()):,}','SUM(revenue_cents) from marts.sales')
kpi(723,124,333,'Deliveries',f'{sum(n for n,m in delivery.values()):,}','SUM(deliveries) from marts.delivery')
table(24,246,574,'Sales mart — daily restaurant sales',['Day','Restaurant','Orders','Revenue (¢)'],[(d,r,n,f'{a:,}') for (d,r),(n,a,m) in sorted(daily.items())[:8]],[112,210,90,120],f'{len(daily):,} groups; first eight shown.')
table(614,246,442,'Delivery mart — mean minutes',['Restaurant','Deliveries','Mean min'],[(r,n,f'{m/n:.2f}') for r,(n,m) in sorted(delivery.items())[:8]],[204,104,104],f'{len(delivery)} restaurants; first eight shown.')
box(24,568,1032,90,'#e7edf4','#d5dfe8',6)
text(40,594,'Different grains, different filter scope',16,'#254d73','bold')
text(40,620,'The day filter applies only to Sales. Delivery is a full-snapshot view with no day column.',14)
text(40,641,'Mean delivery time is shown as stored in each restaurant row, never averaged again.',14)
finish('ftgo-business-reporting-preview.svg')
