#!/bin/bash
set -euo pipefail
superset db upgrade
superset init
# Create the classroom admin only if it does not exist.
python - <<'PY'
from superset.app import create_app
from superset import security_manager
with create_app().app_context():
    if security_manager.find_user(username='admin') is None:
        user = security_manager.add_user('admin', 'Lab', 'Admin', 'admin@example.invalid',
                                         security_manager.find_role('Admin'), 'admin')
        if not user:
            raise RuntimeError('Admin creation failed')
PY
superset import-dashboards -p /lab-bi/ftgo-dashboard.zip -u admin

python /lab-bi/seed_queries.py
