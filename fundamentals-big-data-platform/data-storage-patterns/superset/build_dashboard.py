"""Build both Superset v1 dashboard assets (JSON is valid YAML)."""
import argparse
import json
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
VERSION = '1.0.0'


def uid(name):
    return str(uuid5(NAMESPACE_URL, 'https://sisinflab.poliba.it/ftgo-storage-lab/' + name))


def build(path=ROOT / 'ftgo-dashboard.zip'):
    files = {'metadata.yaml': {'version': VERSION, 'type': 'Dashboard'}}
    dbid = uid('postgres')
    files['databases/FTGO_PostgreSQL.yaml'] = {
        'database_name': 'FTGO PostgreSQL', 'sqlalchemy_uri': 'postgresql+psycopg2://bi_reader:bi-reader@postgres:5432/analytics',
        'expose_in_sqllab': True, 'allow_run_async': False, 'allow_ctas': False, 'allow_cvas': False,
        'allow_dml': False, 'allow_csv_upload': False, 'extra': {}, 'uuid': dbid, 'version': VERSION,
    }
    restaurant = [('restaurant_id','TEXT'), ('restaurant_name','TEXT')]
    definitions = {
        'orders': ('warehouse', [('order_id','TEXT'), *restaurant, ('customer_id','TEXT'), ('day','DATE'),
                  ('amount_cents','INTEGER'), ('delivery_minutes','INTEGER'), ('cuisine','TEXT'), ('segment','TEXT'),
                  ('year','INTEGER'), ('month','INTEGER'), ('day_of_month','INTEGER')],
                   [('orders','COUNT(*)','Orders'), ('revenue_cents','SUM(amount_cents)','Revenue (cents)'),
                    ('avg_minutes','AVG(delivery_minutes)','Mean delivery minutes')], 'One row per accepted order; ordinary view joining all three dimensions, including calendar hierarchy.'),
        'sales': ('marts', [('day','DATE'), *restaurant, ('orders','BIGINT'), ('revenue_cents','BIGINT')],
                  [('order_total','SUM(orders)','Orders'), ('revenue_total','SUM(revenue_cents)','Revenue (cents)')],
                  'One row per day and restaurant.'),
        'delivery': ('marts', [*restaurant, ('deliveries','BIGINT'), ('avg_minutes','NUMERIC(30,2)')],
                     [('delivery_total','SUM(deliveries)','Deliveries')], 'One row per restaurant; mean already computed in the mart.'),
    }
    for name,(schema,columns,metrics,description) in definitions.items():
        files[f'datasets/FTGO_PostgreSQL/{name}.yaml'] = {
            'table_name':name, 'schema':schema, 'main_dttm_col':'day' if name != 'delivery' else None,
            'database_uuid':dbid, 'uuid':uid(name), 'version':VERSION, 'description':description,
            'columns':[{'column_name':n,'type':t,'is_dttm':n=='day','groupby':True,'filterable':True,'is_active':True} for n,t in columns],
            'metrics':[{'metric_name':n,'expression':e,'verbose_name':label,'d3format':',.1f' if n=='avg_minutes' else ',d'} for n,e,label in metrics],
            'cache_timeout':-1,
        }

    def kpi(metric, note):
        return {'metric':metric,'y_axis_format':',d','subheader':note,'header_font_size':0.4,'subheader_font_size':0.15}

    def table(groups, metrics):
        return {'query_mode':'aggregate','groupby':groups,'metrics':metrics,'order_by_cols':[], 'order_desc':True,
                'page_length':15,'row_limit':5000,'include_search':True,'show_cell_bars':False,'table_timestamp_format':'%Y-%m-%d'}

    charts = [
        ('Total orders','orders','big_number_total',kpi('orders','Accepted orders')),
        ('Total revenue (cents)','orders','big_number_total',kpi('revenue_cents','Revenue in cents')),
        ('Revenue by cuisine','orders','pie',{'groupby':['cuisine'],'metric':'revenue_cents','sort_by_metric':True,'show_legend':True,'show_labels':True,'label_type':'key_percent','number_format':',d','donut':True,'innerRadius':35,'outerRadius':75}),
        ('Daily sales by restaurant','orders','table',table(['day','restaurant_name'],['orders','revenue_cents','avg_minutes'])),
        ('Revenue pivot — cuisine, restaurant and segment','orders','pivot_table_v2',{
            'groupbyRows':['cuisine','restaurant_name'],'groupbyColumns':['segment'],'metrics':['revenue_cents'],
            'metricsLayout':'COLUMNS','aggregateFunction':'Sum','rowTotals':True,'colTotals':True,
            'rowSubTotals':True,'colSubTotals':False,'transposePivot':False,'combineMetric':False,
            'valueFormat':',d','rowOrder':'key_a_to_z','colOrder':'key_a_to_z','row_limit':5000}),
        ('Sales mart — orders','sales','big_number_total',kpi('order_total','Sum of daily order counts')),
        ('Sales mart — revenue (cents)','sales','big_number_total',kpi('revenue_total','Sum of daily revenue')),
        ('Delivery mart — deliveries','delivery','big_number_total',kpi('delivery_total','Full snapshot')),
        ('Sales mart — daily restaurant sales','sales','table',table(['day','restaurant_name'],['order_total','revenue_total'])),
        ('Delivery mart — mean minutes by restaurant','delivery','table',{
            'query_mode':'raw','all_columns':['restaurant_id','restaurant_name','deliveries','avg_minutes'],
            'order_by_cols':[],'page_length':15,'row_limit':5000,'include_search':True,'show_cell_bars':False}),
    ]
    for i,(name,ds,viz,params) in enumerate(charts,1):
        files[f'charts/chart_{i}.yaml'] = {'slice_name':name,'viz_type':viz,'uuid':uid(f'chart-{i}'),'version':VERSION,'dataset_uuid':uid(ds),
            'cache_timeout':-1,'params':{'datasource':'1__table','viz_type':viz,'slice_id':i,'time_range':'No filter','adhoc_filters':[],'row_limit':1000,**params}}

    def select_filter(column, dataset='orders', excluded=()):
        return {'id':'NATIVE_FILTER-'+column, 'name':column.replace('_',' ').title(), 'filterType':'filter_select',
                'targets':[{'datasetUuid':uid(dataset),'column':{'name':column}}], 'defaultDataMask':{'extraFormData':{},'filterState':{},'ownState':{}},
                'controlValues':{'enableEmptyFilter':False,'defaultToFirstItem':False,'multiSelect':True,'searchAllOptions':False,'inverseSelection':False},
                'cascadeParentIds':[],'scope':{'rootPath':['ROOT_ID'],'excluded':list(excluded)},'type':'NATIVE_FILTER','description':''}

    def dashboard(key,title,slug,rows,filters):
        rowids=[f'ROW-{i}' for i in range(len(rows))]
        pos={'DASHBOARD_VERSION_KEY':'v2','ROOT_ID':{'id':'ROOT_ID','type':'ROOT','children':['GRID_ID']},
             'GRID_ID':{'id':'GRID_ID','type':'GRID','children':rowids,'parents':['ROOT_ID']},
             'HEADER_ID':{'id':'HEADER_ID','type':'HEADER','meta':{'text':title}}}
        for rid,row in zip(rowids,rows):
            pos[rid]={'id':rid,'type':'ROW','children':[f'CHART-{i}' for i,w,h in row],
                      'parents':['ROOT_ID','GRID_ID'],'meta':{'background':'BACKGROUND_TRANSPARENT'}}
            for i,w,h in row:
                pos[f'CHART-{i}']={'id':f'CHART-{i}','type':'CHART','children':[],'parents':['ROOT_ID','GRID_ID',rid],
                    'meta':{'chartId':i,'uuid':uid(f'chart-{i}'),'sliceName':charts[i-1][0],'width':w,'height':h}}
        files[f'dashboards/{slug}.yaml']={'dashboard_title':title,'slug':slug,'published':True,'uuid':uid(key),'version':VERSION,'position':pos,
            'metadata':{'native_filter_configuration':filters,'refresh_frequency':0,'timed_refresh_immune_slices':[],
                        'expanded_slices':{},'default_filters':'{}','color_scheme':'supersetColors'},'css':''}

    # Preserve the original dashboard UUID, slug and existing four chart UUIDs.
    dashboard('dashboard','FTGO Multidimensional Analysis','ftgo-analytics',
              [[(1,6,22),(2,6,22)],[(3,5,50),(5,7,50)],[(4,12,52)]],
              [select_filter(c) for c in ('day','cuisine','segment','restaurant_name')])
    dashboard('business-reporting','FTGO Business Reporting','ftgo-business-reporting',
              [[(6,4,22),(7,4,22),(8,4,22)],[(9,7,52),(10,5,52)]],
              [select_filter('day','sales',excluded=(8,10))])
    with ZipFile(path,'w',ZIP_DEFLATED) as z:
        for name,value in files.items():
            z.writestr('ftgo_dashboard/'+name,json.dumps(value,indent=2)+'\n')

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'ftgo-dashboard.zip',
                        help='Destination ZIP (use a writable directory inside the container)')
    build(parser.parse_args().output)
