"""One registry for the saved SQL Lab queries and the live smoke check."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SQL = Path('/lab-sql') if Path('/lab-sql').is_dir() else ROOT.parent / 'sql'
QUERIES = {
    'FTGO OLAP — CUBE': (ROOT/'queries'/'cube.sql', 'Eight grouping sets on day, cuisine and segment; grouping_mask identifies subtotals.'),
    'FTGO OLAP — ROLLUP': (ROOT/'queries'/'rollup.sql', 'Restaurant to cuisine to grand total.'),
    'FTGO Star — direct joins': (SQL/'star_access'/'direct.sql', 'Monthly revenue and order count by cuisine and customer segment; explicit joins to all three dimensions.'),
    'FTGO Star — warehouse view': (SQL/'star_access'/'view.sql', 'Same aggregation through the non-materialized order-grain view.'),
    'FTGO Star — direct CUBE': (SQL/'olap'/'cube.sql', 'Native cube over the physical star schema; compare with FTGO OLAP — CUBE.'),
    'FTGO Star — direct ROLLUP': (SQL/'olap'/'rollup.sql', 'Native roll-up over the physical star schema; compare with FTGO OLAP — ROLLUP.'),
}
