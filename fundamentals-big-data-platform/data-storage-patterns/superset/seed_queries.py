"""Register six read-only saved queries for the classroom admin (idempotent)."""
from superset.app import create_app
from query_specs import QUERIES

with create_app().app_context():
    # ORM models require the encryption extension initialized by create_app().
    from superset import db, security_manager
    from superset.models.core import Database
    from superset.models.sql_lab import SavedQuery

    admin = security_manager.find_user(username='admin')
    database = db.session.query(Database).filter_by(database_name='FTGO PostgreSQL').one()
    for label, (path, description) in QUERIES.items():
        query = db.session.query(SavedQuery).filter_by(user_id=admin.id, db_id=database.id, label=label).one_or_none()
        if query is None:
            query = SavedQuery(user_id=admin.id, db_id=database.id, label=label)
            db.session.add(query)
        query.schema = 'warehouse'
        query.description = description
        query.sql = path.read_text()
    db.session.commit()
