"""Opt-in dialect test. Use a disposable PostgreSQL database / schema-owner login."""

import os
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from engwatch.main import create_app


@pytest.mark.skipif(
    not os.getenv("TEST_POSTGRES_URL"),
    reason="set TEST_POSTGRES_URL to a disposable PostgreSQL database",
)
def test_pg_preview_claim_and_audit_triggers():
    url = make_url(os.environ["TEST_POSTGRES_URL"])
    assert url.drivername == "postgresql+psycopg"
    schema = "engwatch_test_" + uuid.uuid4().hex
    admin = create_engine(url, hide_parameters=True)
    with admin.begin() as db:
        db.exec_driver_sql("CREATE SCHEMA " + schema)
    try:
        scoped = url.update_query_dict({"options": "-csearch_path=" + schema})
        app = create_app(
            scoped.render_as_string(hide_password=False), demo=True, public=False
        )
        with TestClient(app) as c:
            base = "/cases/DEMO-005"
            body = {
                "visibility": "PRIVATE",
                "version": "1.4",
                "text": "Reviewed local test note.",
            }
            p = c.post(base + "/draft", json=body)
            assert p.status_code == 200
            b = dict(**body, confirmed=True, preview_hash=p.json()["preview_hash"])
            assert c.post(base + "/update", json=b).status_code == 200
            assert (
                c.post(base + "/update", json=b).status_code == 409
                and len(c.get("/audit").json()) == 2
            )
            for statement in (
                "DELETE FROM audit_log",
                "TRUNCATE audit_log",
                "UPDATE audit_log SET action='changed'",
            ):
                with pytest.raises(
                    DBAPIError
                ), app.state.svc.store.engine.begin() as db:
                    db.exec_driver_sql(statement)
    finally:
        with admin.begin() as db:
            db.exec_driver_sql("DROP SCHEMA " + schema + " CASCADE")
        admin.dispose()
