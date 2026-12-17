"""Small cross-dialect store. Ledger entries are insert-only; see deploy.sql."""

import hashlib, json, secrets, time
from datetime import datetime, timezone
from sqlalchemy import (
    create_engine,
    MetaData,
    Table,
    Column,
    String,
    Integer,
    Text,
    select,
    insert,
    delete,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.dialects.postgresql import insert as pg_insert
from fastapi import HTTPException

meta = MetaData()


def col(n):
    return Column(n, Text, nullable=False)


ledger = Table(
    "audit_log",
    meta,
    Column("id", Integer, primary_key=True),
    *map(
        col,
        [
            "at",
            "user_id",
            "case_id",
            "action",
            "draft_hash",
            "before_state",
            "after_state",
            "operation",
        ],
    ),
)
previews = Table(
    "previews",
    meta,
    Column("token", String(64), primary_key=True),
    *map(
        col,
        [
            "user_id",
            "case_id",
            "target",
            "visibility",
            "digest",
            "upstream",
            "snapshot",
        ],
    ),
    Column("expires", Integer, nullable=False),
)
locks = Table(
    "delivery_locks",
    meta,
    Column("case_id", String, primary_key=True),
    col("operation"),
)
releases = Table(
    "release_map", meta, Column("key", String, primary_key=True), col("value")
)
prefs = Table("user_prefs", meta, Column("key", String, primary_key=True), col("value"))
verdicts = Table(
    "cached_verdicts",
    meta,
    Column("key", String, primary_key=True),
    col("value"),
    Column("expires", Integer, nullable=False),
)
demo_posts = Table(
    "demo_comments",
    meta,
    Column("id", Integer, primary_key=True),
    col("case_id"),
    col("value"),
)


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class Store:
    def __init__(self, url):
        self.engine = create_engine(
            url,
            connect_args=(
                {"check_same_thread": False, "timeout": 15}
                if url.startswith("sqlite")
                else {}
            ),
            hide_parameters=True,
            pool_pre_ping=True,
        )

    def init(self, install=True):
        if not install:
            return
        meta.create_all(self.engine)
        with self.engine.begin() as db:
            if self.engine.dialect.name == "sqlite":
                for verb in ("UPDATE", "DELETE"):
                    db.exec_driver_sql(
                        f"CREATE TRIGGER IF NOT EXISTS immutable_{verb} BEFORE {verb} ON audit_log BEGIN SELECT RAISE(ABORT,'immutable audit log'); END"
                    )
            else:
                db.exec_driver_sql(
                    "CREATE OR REPLACE FUNCTION engwatch_immutable() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'immutable audit log'; END $$"
                )
                db.exec_driver_sql(
                    "DROP TRIGGER IF EXISTS immutable_audit ON audit_log"
                )
                db.exec_driver_sql(
                    "CREATE TRIGGER immutable_audit BEFORE UPDATE OR DELETE OR TRUNCATE ON audit_log FOR EACH STATEMENT EXECUTE FUNCTION engwatch_immutable()"
                )

    def put(self, table, key, **fields):
        build = pg_insert if self.engine.dialect.name == "postgresql" else sqlite_insert
        with self.engine.begin() as db:
            db.execute(
                build(table)
                .values(key=key, **fields)
                .on_conflict_do_update(index_elements=["key"], set_=fields)
            )

    def get(self, table, key):
        with self.engine.connect() as db:
            return (
                db.execute(select(table).where(table.c.key == key)).mappings().first()
            )

    def prune(self):
        with self.engine.begin() as db:
            for table in (previews, verdicts):
                db.execute(delete(table).where(table.c.expires <= int(time.time())))

    def create_preview(self, **data):
        token = secrets.token_urlsafe(32)
        with self.engine.begin() as db:
            db.execute(delete(previews).where(previews.c.expires <= int(time.time())))
            db.execute(
                insert(previews).values(
                    token=digest(token), expires=int(time.time()) + 300, **data
                )
            )
        return token

    def add_audit(self, db, op, user, case, h, action, before, after):
        db.execute(
            insert(ledger).values(
                operation=op,
                at=now(),
                user_id=user,
                case_id=case,
                draft_hash=h,
                action=action,
                before_state=canonical(before),
                after_state=canonical(after),
            )
        )

    def claim(self, token, binding, before):
        op = secrets.token_hex(12)
        try:
            with self.engine.begin() as db:
                query = delete(previews).where(
                    previews.c.token == digest(token),
                    previews.c.expires > int(time.time()),
                )
                for k, v in binding.items():
                    query = query.where(previews.c[k] == v)
                # Deletion, case lock and durable intent commit together, before external I/O.
                row = db.execute(query.returning(previews.c.upstream)).first()
                if not row:
                    raise HTTPException(
                        409,
                        "Review expired, changed or already used. Create a new preview.",
                    )
                db.execute(
                    insert(locks).values(case_id=binding["case_id"], operation=op)
                )
                self.add_audit(
                    db,
                    op,
                    binding["user_id"],
                    binding["case_id"],
                    binding["digest"],
                    "CONFIRMED",
                    before,
                    {"delivery": "pending", "visibility": binding["visibility"]},
                )
            return op, row[0]
        except IntegrityError as e:
            raise HTTPException(
                409,
                "Another delivery is pending. Check the audit trail before retrying.",
            ) from e

    def finish(self, op, binding, before, after, success):
        with self.engine.begin() as db:
            self.add_audit(
                db,
                op,
                binding["user_id"],
                binding["case_id"],
                binding["digest"],
                "POSTED" if success else "OUTCOME_UNKNOWN",
                before,
                after,
            )
            if success:
                db.execute(
                    delete(previews).where(previews.c.case_id == binding["case_id"])
                )
                db.execute(delete(locks).where(locks.c.operation == op))

    def audit(self, ids):
        with self.engine.connect() as db:
            rows = db.execute(
                select(ledger)
                .where(ledger.c.case_id.in_(ids))
                .order_by(ledger.c.id.desc())
                .limit(500)
            ).mappings()
            return [
                dict(
                    x,
                    before_state=json.loads(x["before_state"]),
                    after_state=json.loads(x["after_state"]),
                )
                for x in rows
            ]

    def mock_comments(self, case):
        with self.engine.connect() as db:
            return [
                json.loads(s)
                for s in db.execute(
                    select(demo_posts.c.value)
                    .where(demo_posts.c.case_id == case)
                    .order_by(demo_posts.c.id)
                ).scalars()
            ]

    def mock_post(self, case, comment):
        with self.engine.begin() as db:
            db.execute(
                insert(demo_posts).values(case_id=case, value=canonical(comment))
            )
