import atexit
from contextlib import contextmanager

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

_pool = None


def init_db(app):
    global _pool
    if _pool is not None:
        return _pool

    dsn = app.config["DATABASE_URL"]
    _pool = ConnectionPool(
        conninfo=dsn,
        min_size=1,
        max_size=6,
        timeout=15,
        kwargs={"row_factory": dict_row},
        open=True,
    )
    atexit.register(close_db)
    return _pool


def close_db():
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


def _get_pool():
    if _pool is None:
        raise RuntimeError("Database pool has not been initialized.")
    return _pool


@contextmanager
def get_conn():
    with _get_pool().connection() as conn:
        yield conn


def fetch_all(sql, params=None):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
        conn.rollback()
        return rows


def fetch_one(sql, params=None):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            row = cur.fetchone()
        conn.rollback()
        return row


@contextmanager
def transaction():
    with get_conn() as conn:
        try:
            with conn.cursor() as cur:
                yield cur
            conn.commit()
        except Exception:
            conn.rollback()
            raise


@contextmanager
def rolled_back_transaction():
    with get_conn() as conn:
        try:
            with conn.cursor() as cur:
                yield cur
        finally:
            conn.rollback()
