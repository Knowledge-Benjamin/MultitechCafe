import logging
from contextlib import contextmanager

try:
    import psycopg2
    from psycopg2.extras import RealDictCursor, execute_values
except ImportError as exc:
    raise RuntimeError(
        "PostgreSQL support is missing. Install the project requirements with "
        "'python -m pip install -r requirements.txt'."
    ) from exc

from .config import Settings
from .seed_menu import STARTER_MENU

logger = logging.getLogger(__name__)
CONNECTION_TIMEOUT_SECONDS = 30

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
    seed_key TEXT,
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
    tracking_token_hash TEXT,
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

    def _connect(self):
        if self._settings.database_url:
            return psycopg2.connect(
                self._settings.database_url,
                connect_timeout=CONNECTION_TIMEOUT_SECONDS,
            )
        return psycopg2.connect(
            host=self._settings.database_host,
            port=self._settings.database_port,
            dbname=self._settings.database_name,
            user=self._settings.database_user,
            password=self._settings.database_password,
            connect_timeout=CONNECTION_TIMEOUT_SECONDS,
        )

    @contextmanager
    def transaction(self):
        connection = None
        try:
            connection = self._connect()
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
                cursor.execute(
                    "ALTER TABLE menu_items ADD COLUMN IF NOT EXISTS seed_key TEXT"
                )
                cursor.execute(
                    "ALTER TABLE cafe_orders ADD COLUMN IF NOT EXISTS tracking_token_hash TEXT"
                )
                cursor.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS menu_items_seed_key_idx "
                    "ON menu_items (seed_key) WHERE seed_key IS NOT NULL"
                )
                cursor.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS cafe_orders_tracking_token_hash_idx "
                    "ON cafe_orders (tracking_token_hash)"
                )
                rows = [
                    (
                        "multitech-starter-{}".format(index + 1),
                        name,
                        category,
                        description,
                        price,
                        True,
                    )
                    for index, (category, name, description, price) in enumerate(STARTER_MENU)
                ]
                execute_values(
                    cursor,
                    "INSERT INTO menu_items "
                    "(seed_key, name, category, description, unit_price, is_active) "
                    "SELECT seed.seed_key, seed.name, seed.category, seed.description, "
                    "seed.unit_price, seed.is_active "
                    "FROM (VALUES %s) AS seed "
                    "(seed_key, name, category, description, unit_price, is_active) "
                    "WHERE NOT EXISTS (SELECT 1 FROM menu_items existing "
                    "WHERE LOWER(existing.name) = LOWER(seed.name)) "
                    "ON CONFLICT DO NOTHING",
                    rows,
                )
                inserted_count = cursor.rowcount
        logger.info(
            "PostgreSQL schema ready; inserted %d starter menu items "
            "(%d catalog items available).",
            inserted_count,
            len(STARTER_MENU),
        )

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
