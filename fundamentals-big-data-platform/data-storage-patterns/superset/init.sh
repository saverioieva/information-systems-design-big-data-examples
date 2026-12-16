#!/bin/bash
set -euo pipefail
# /lab-bi is a read-only bind mount. Rebuild from source on every initialization,
# rather than relying on a generated ZIP being tracked in Git.
bundle_dir="$(mktemp -d)"
trap 'rm -rf -- "$bundle_dir"' EXIT
bundle="$bundle_dir/ftgo-dashboard.zip"
python /lab-bi/build_dashboard.py --output "$bundle"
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
superset import-dashboards -p "$bundle" -u admin

python /lab-bi/seed_queries.py
