"""Offline structural and semantic validation of the generated BI assets."""
import json
import subprocess
import sys
from tempfile import TemporaryDirectory
from pathlib import Path
from uuid import UUID
from zipfile import ZipFile
from unittest import TestCase, main

ROOT=Path(__file__).parent


class BundleTest(TestCase):
    def setUp(self):
        # Exercise the same CLI as init.sh, with no prebuilt bundle required.
        with TemporaryDirectory() as work:
            output = Path(work) / 'ftgo-dashboard.zip'
            subprocess.run([sys.executable, str(ROOT / 'build_dashboard.py'),
                            '--output', str(output)], check=True)
            with ZipFile(output) as z:
                self.assertIsNone(z.testzip())
                self.files={n.removeprefix('ftgo_dashboard/'):json.loads(z.read(n)) for n in z.namelist()}
        self.database=self.files['databases/FTGO_PostgreSQL.yaml']
        self.datasets={v['uuid']:v for k,v in self.files.items() if k.startswith('datasets/')}
        self.charts={v['uuid']:v for k,v in self.files.items() if k.startswith('charts/')}
        self.dashboards={v['slug']:v for k,v in self.files.items() if k.startswith('dashboards/')}

    def test_bundle_integrity_and_references(self):
        self.assertEqual(self.files['metadata.yaml']['version'],'1.0.0')
        self.assertEqual(len(self.datasets),3)
        self.assertEqual(len(self.charts),10)
        self.assertEqual(len(self.dashboards),2)
        self.assertEqual({(d['schema'],d['table_name']) for d in self.datasets.values()}, {('warehouse','orders'),('marts','sales'),('marts','delivery')})
        for d in self.datasets.values():
            self.assertEqual(d['database_uuid'],self.database['uuid'])
        all_uuids=[v['uuid'] for v in [self.database,*self.datasets.values(),*self.charts.values(),*self.dashboards.values()]]
        self.assertEqual(len({UUID(v) for v in all_uuids}),16)
        all_chart_refs=set()
        for dashboard in self.dashboards.values():
            pos=dashboard['position']
            chart_refs={v['meta']['uuid'] for v in pos.values() if isinstance(v,dict) and v['type']=='CHART'}
            self.assertEqual(len(chart_refs),5)
            self.assertFalse(all_chart_refs & chart_refs)
            all_chart_refs.update(chart_refs)
            for v in pos.values():
                if isinstance(v,dict):
                    self.assertTrue(all(c in pos for c in v.get('children',[])))
                    self.assertTrue(all(p in pos for p in v.get('parents',[])))
                    if v['type']=='ROW':
                        self.assertEqual(sum(pos[c]['meta']['width'] for c in v['children']),12)
            self.assertTrue(dashboard['published'])
            self.assertEqual({self.datasets[self.charts[c]['dataset_uuid']]['table_name'] for c in chart_refs},
                             {'orders'} if dashboard['slug']=='ftgo-analytics' else {'sales','delivery'})
        self.assertEqual(all_chart_refs,set(self.charts))
        self.assertIn('bi_reader:',self.database['sqlalchemy_uri'])
        self.assertFalse(self.database['allow_dml'])

    def test_chart_fields_and_correct_mart_aggregation(self):
        for chart in self.charts.values():
            ds=self.datasets[chart['dataset_uuid']]
            cols={c['column_name'] for c in ds['columns']}
            metrics={m['metric_name']:m['expression'] for m in ds['metrics']}
            p=chart['params']
            for field in ('groupby','groupbyRows','groupbyColumns','all_columns'):
                self.assertTrue(set(p.get(field,[])) <= cols)
            self.assertTrue(set(p.get('metrics',[])) <= metrics.keys())
            if 'metric' in p:
                self.assertIn(p['metric'],metrics)
            if ds['table_name']=='sales':
                self.assertEqual(metrics,{'order_total':'SUM(orders)','revenue_total':'SUM(revenue_cents)'})
            if ds['table_name']=='delivery':
                self.assertEqual(metrics,{'delivery_total':'SUM(deliveries)'})
                if chart['viz_type']=='table':
                    self.assertEqual(p['query_mode'],'raw')
                    self.assertIn('avg_minutes',p['all_columns'])
        pivot=next(c for c in self.charts.values() if c['viz_type']=='pivot_table_v2')['params']
        self.assertEqual(pivot['aggregateFunction'],'Sum')
        self.assertEqual(pivot['groupbyRows'],['cuisine','restaurant_name'])
        self.assertEqual(pivot['groupbyColumns'],['segment'])

    def test_filter_scopes(self):
        for slug,dashboard in self.dashboards.items():
            filters=dashboard['metadata']['native_filter_configuration']
            positions=[v for v in dashboard['position'].values() if isinstance(v,dict) and v['type']=='CHART']
            if slug=='ftgo-analytics':
                self.assertEqual({f['targets'][0]['column']['name'] for f in filters},{'day','cuisine','restaurant_name','segment'})
            else:
                self.assertEqual([f['targets'][0]['column']['name'] for f in filters],['day'])
                self.assertEqual(set(filters[0]['scope']['excluded']),{v['meta']['chartId'] for v in positions if self.datasets[self.charts[v['meta']['uuid']]['dataset_uuid']]['table_name']=='delivery'})
            for f in filters:
                t=f['targets'][0]
                self.assertIn(t['column']['name'],{c['column_name'] for c in self.datasets[t['datasetUuid']]['columns']})
                self.assertTrue(set(f['scope']['excluded']) <= {v['meta']['chartId'] for v in positions})

    def test_saved_sql_reads_authorized_view(self):
        for op in ('cube','rollup'):
            sql=(ROOT/'queries'/f'{op}.sql').read_text().upper()
            self.assertIn('FROM WAREHOUSE.ORDERS',sql)
            self.assertIn(f'GROUP BY {op.upper()}',sql)
            self.assertNotIn('FACT_ORDERS',sql)
            self.assertIn('GROUPING(',sql)


    def test_calendar_and_saved_star_queries(self):
        from query_specs import QUERIES
        orders = next(d for d in self.datasets.values() if d['table_name']=='orders')
        types = {c['column_name']:c['type'] for c in orders['columns']}
        self.assertTrue(all(types[k]=='INTEGER' for k in ('year','month','day_of_month')))
        self.assertEqual(len(QUERIES),6)
        for label,(path,_) in QUERIES.items():
            sql=path.read_text().upper()
            if 'DIRECT' in label.upper():
                self.assertIn('FROM WAREHOUSE.FACT_ORDERS',sql)
                for dim in ('DIM_DATE','DIM_RESTAURANT','DIM_CUSTOMER'):
                    self.assertIn('JOIN WAREHOUSE.'+dim,sql)
            else:
                self.assertIn('FROM WAREHOUSE.ORDERS',sql)
        grants=(ROOT/'warehouse-reader.sql').read_text().upper()
        for name in ('FACT_ORDERS','DIM_DATE','DIM_RESTAURANT','DIM_CUSTOMER'):
            self.assertIn('WAREHOUSE.'+name,grants)
        self.assertNotIn('GRANT ALL',grants)
        self.assertNotIn('GRANT INSERT',grants)


if __name__=='__main__':
    main()
