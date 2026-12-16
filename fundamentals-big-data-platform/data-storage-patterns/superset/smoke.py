"""Verify BI metadata and real read-only PostgreSQL queries; not browser rendering."""
import json
from collections import Counter
from query_specs import QUERIES
from superset.app import create_app
import psycopg2

with create_app().app_context():
    # ORM models require the encryption extension initialized by create_app().
    from superset import db, security_manager
    from superset.models.dashboard import Dashboard
    from superset.models.core import Database
    from superset.models.sql_lab import SavedQuery
    from superset.connectors.sqla.models import SqlaTable

    database = db.session.query(Database).filter_by(database_name='FTGO PostgreSQL').one()
    datasets = {(t.schema,t.table_name): t for t in db.session.query(SqlaTable).filter_by(database_id=database.id)}
    assert {('warehouse','orders'),('marts','sales'),('marts','delivery')} <= set(datasets)
    assert {'year','month','day_of_month'} <= {c.column_name for c in datasets['warehouse','orders'].columns}
    expected = {
        'ftgo-analytics': ('FTGO Multidimensional Analysis', {'warehouse.orders':5}),
        'ftgo-business-reporting': ('FTGO Business Reporting', {'marts.sales':3,'marts.delivery':2}),
    }
    for slug,(title,counts) in expected.items():
        dashboard = db.session.query(Dashboard).filter_by(slug=slug).one()
        assert dashboard.published and dashboard.dashboard_title == title
        actual = {}
        for chart in dashboard.slices:
            key = f'{chart.table.schema}.{chart.table.table_name}'
            actual[key] = actual.get(key,0)+1
        assert actual == counts, (slug,actual)
        filters = json.loads(dashboard.json_metadata)['native_filter_configuration']
        if slug == 'ftgo-analytics':
            assert {f['targets'][0]['column']['name'] for f in filters} == {'day','cuisine','segment','restaurant_name'}
            assert all(f['targets'][0]['datasetId'] == datasets['warehouse','orders'].id for f in filters)
            assert any(s.viz_type == 'pivot_table_v2' for s in dashboard.slices)
        else:
            assert len(filters) == 1 and filters[0]['targets'][0]['datasetId'] == datasets['marts','sales'].id
            assert set(filters[0]['scope']['excluded']) == {s.id for s in dashboard.slices if s.table.table_name=='delivery'}
    admin = security_manager.find_user(username='admin')
    saved_sql = {}
    for label,(path,_) in QUERIES.items():
        q = db.session.query(SavedQuery).filter_by(user_id=admin.id,db_id=database.id,label=label).one()
        assert q.sql == path.read_text()
        saved_sql[label] = q.sql

with psycopg2.connect('host=postgres dbname=analytics user=bi_reader password=bi-reader') as conn:
    with conn.cursor() as cur:
        cur.execute('SELECT count(*), sum(amount_cents) FROM warehouse.orders')
        orders, revenue = cur.fetchone()
        assert orders > 0, 'Run ETL first'
        cur.execute('SELECT count(*), sum(amount_cents) FROM warehouse.fact_orders')
        assert cur.fetchone() == (orders,revenue)
        cur.execute('SELECT count(*) FROM warehouse.orders w JOIN warehouse.dim_date d ON w.day = d.day WHERE (w.year,w.month,w.day_of_month) IS DISTINCT FROM (d.year,d.month,d.day_of_month)')
        assert cur.fetchone()[0] == 0
        for direct,view in [('FTGO Star — direct joins','FTGO Star — warehouse view'),
                            ('FTGO Star — direct CUBE','FTGO OLAP — CUBE'),
                            ('FTGO Star — direct ROLLUP','FTGO OLAP — ROLLUP')]:
            cur.execute(saved_sql[direct])
            columns = [c.name for c in cur.description]
            rows = Counter(cur.fetchall())
            cur.execute(saved_sql[view])
            assert columns == [c.name for c in cur.description] and rows == Counter(cur.fetchall()), (direct,view)
        for label in ('FTGO Star — direct joins','FTGO Star — warehouse view'):
            cur.execute('EXPLAIN ' + saved_sql[label])
            assert cur.fetchall(), label
        cur.execute('SELECT sum(orders), sum(revenue_cents) FROM marts.sales')
        assert cur.fetchone() == (orders, revenue)
        cur.execute('SELECT sum(deliveries) FROM marts.delivery')
        assert cur.fetchone()[0] == orders
        cur.execute('''SELECT count(*) FROM marts.delivery d JOIN (
          SELECT restaurant_id, count(*) AS deliveries, round(avg(delivery_minutes),2) AS avg_minutes
          FROM warehouse.orders GROUP BY restaurant_id
        ) w USING (restaurant_id) WHERE d.deliveries <> w.deliveries OR d.avg_minutes <> w.avg_minutes''')
        assert cur.fetchone()[0] == 0
        for op, masks in [('cube',set(range(8))),('rollup',{0,1,3})]:
            cur.execute(saved_sql[f'FTGO OLAP — {op.upper()}'])
            totals = {}
            for *dimensions, mask, n, amount in cur.fetchall():
                prev = totals.get(mask,(0,0))
                totals[mask] = (prev[0]+n,prev[1]+amount)
            assert set(totals)==masks and all(v==(orders,revenue) for v in totals.values()), (op,totals)
        for table in ('warehouse.orders','warehouse.fact_orders','warehouse.dim_date','warehouse.dim_restaurant','warehouse.dim_customer','marts.sales','marts.delivery'):
            cur.execute("SELECT has_table_privilege(current_user, %s, 'SELECT'), has_table_privilege(current_user, %s, 'INSERT,UPDATE,DELETE,TRUNCATE')", (table,table))
            assert cur.fetchone() == (True,False), table
        cur.execute("SELECT has_table_privilege(current_user, 'warehouse.quality', 'SELECT')")
        assert cur.fetchone() == (False,)
print(f'PASS: two dashboards, ten charts, three datasets, five filters, six saved queries, direct/view equivalence, EXPLAIN, read-only dimensional access and OLAP reconciliation: {orders} orders, {revenue} cents')
print('Open both dashboards in a browser to verify actual rendering, filters and chart queries.')
