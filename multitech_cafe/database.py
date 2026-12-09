import logging
from contextlib import contextmanager

try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
except ImportError as exc:
    raise RuntimeError(
        "PostgreSQL support is missing. Install the project requirements with "
        "'python -m pip install -r requirements.txt'."
    ) from exc

from .config import Settings

logger = logging.getLogger(__name__)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS staff_users (
    id BIGSERIAL PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin', 'cashier', 'kitchen')),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS menu_items (
    id BIGSERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'General',
    description TEXT NOT NULL DEFAULT '',
    unit_price BIGINT NOT NULL CHECK (unit_price >= 0),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS cafe_orders (
    id BIGSERIAL PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'preparing', 'ready', 'completed', 'cancelled')),
    payment_status TEXT NOT NULL DEFAULT 'unpaid'
        CHECK (payment_status IN ('unpaid', 'paid')),
    source TEXT NOT NULL CHECK (source IN ('pos', 'qr')),
    customer_name TEXT NOT NULL DEFAULT '',
    table_label TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS order_items (
    id BIGSERIAL PRIMARY KEY,
    order_id BIGINT NOT NULL REFERENCES cafe_orders(id) ON DELETE CASCADE,
    menu_item_id BIGINT REFERENCES menu_items(id) ON DELETE SET NULL,
    item_name TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity BETWEEN 1 AND 99),
    unit_price BIGINT NOT NULL CHECK (unit_price >= 0)
);

CREATE TABLE IF NOT EXISTS payments (
    id BIGSERIAL PRIMARY KEY,
    order_id BIGINT NOT NULL UNIQUE REFERENCES cafe_orders(id),
    amount BIGINT NOT NULL CHECK (amount >= 0),
    method TEXT NOT NULL CHECK (method IN ('cash', 'card', 'other')),
    recorded_by BIGINT NOT NULL REFERENCES staff_users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS cafe_orders_created_at_idx ON cafe_orders(created_at DESC);
CREATE INDEX IF NOT EXISTS cafe_orders_status_idx ON cafe_orders(status);
CREATE INDEX IF NOT EXISTS order_items_order_id_idx ON order_items(order_id);
"""


class PostgresDatabase:
    def __init__(self, settings: Settings):
        self._settings = settings

    @contextmanager
    def transaction(self):
        connection = None
        try:
            if self._settings.database_url:
                connection = psycopg2.connect(
                    self._settings.database_url,
                    connect_timeout=5,
                )
            else:
                connection = psycopg2.connect(
                    host=self._settings.database_host,
                    port=self._settings.database_port,
                    dbname=self._settings.database_name,
                    user=self._settings.database_user,
                    password=self._settings.database_password,
                    connect_timeout=5,
                )
            yield connection
            connection.commit()
        except Exception:
            if connection is not None:
                connection.rollback()
            logger.exception("PostgreSQL transaction failed.")
            raise
        finally:
            if connection is not None:
                connection.close()

    def initialize_schema(self) -> None:
        with self.transaction() as connection:
            with connection.cursor() as cursor:
                cursor.execute(SCHEMA_SQL)
        logger.info("PostgreSQL schema is ready.")

    def check_connection(self):
        with self.transaction() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT current_database(), current_user")
                return cursor.fetchone()

    def fetch_all(self, query, parameters=()):
        with self.transaction() as connection:
            with connection.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(query, parameters)
                return [dict(row) for row in cursor.fetchall()]

    def fetch_one(self, query, parameters=()):
        with self.transaction() as connection:
            with connection.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(query, parameters)
                row = cursor.fetchone()
                return dict(row) if row is not None else None
