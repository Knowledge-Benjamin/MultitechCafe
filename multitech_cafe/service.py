import hashlib
import hmac
import re
import secrets
from collections import Counter

from .database import PostgresDatabase

ROLES = ("admin", "cashier", "kitchen")
ORDER_STATUSES = ("pending", "preparing", "ready", "completed", "cancelled")
PAYMENT_METHODS = ("cash", "card", "other")
_PASSWORD_ITERATIONS = 310_000


class CafeService:
    def __init__(self, database: PostgresDatabase):
        self._database = database

    @staticmethod
    def hash_password(password: str) -> str:
        if len(password) < 10:
            raise ValueError("Passwords must be at least 10 characters long.")
        salt = secrets.token_bytes(16)
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt, _PASSWORD_ITERATIONS
        )
        return "pbkdf2_sha256${}${}${}".format(
            _PASSWORD_ITERATIONS, salt.hex(), digest.hex()
        )

    @staticmethod
    def verify_password(password: str, stored_hash: str) -> bool:
        try:
            algorithm, iterations, salt_hex, digest_hex = stored_hash.split("$", 3)
            if algorithm != "pbkdf2_sha256":
                return False
            digest = hashlib.pbkdf2_hmac(
                "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations)
            )
            return hmac.compare_digest(digest.hex(), digest_hex)
        except (ValueError, TypeError):
            return False

    @staticmethod
    def normalize_cart(lines):
        quantities = Counter()
        for item_id, quantity in lines:
            item_id = int(item_id)
            quantity = int(quantity)
            if item_id < 1:
                raise ValueError("Menu item IDs must be positive.")
            if not 1 <= quantity <= 99:
                raise ValueError("Each item quantity must be between 1 and 99.")
            quantities[item_id] += quantity
        if not quantities:
            raise ValueError("Add at least one item to the order.")
        if any(quantity > 99 for quantity in quantities.values()):
            raise ValueError("The quantity of an item cannot exceed 99.")
        return dict(quantities)

    def authenticate(self, username: str, password: str):
        user = self._database.fetch_one(
            "SELECT id, username, password_hash, role FROM staff_users "
            "WHERE username = %s AND is_active = TRUE",
            (username.strip(),),
        )
        if user is None or not self.verify_password(password, user["password_hash"]):
            return None
        return {key: user[key] for key in ("id", "username", "role")}

    def create_user(self, username: str, password: str, role: str):
        username = username.strip()
        if not username or len(username) > 80:
            raise ValueError("Enter a username no longer than 80 characters.")
        if role not in ROLES:
            raise ValueError("Select a valid staff role.")
        password_hash = self.hash_password(password)
        with self._database.transaction() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO staff_users (username, password_hash, role) "
                    "VALUES (%s, %s, %s) RETURNING id, username, role, is_active",
                    (username, password_hash, role),
                )
                return dict(zip(("id", "username", "role", "is_active"), cursor.fetchone()))

    def list_users(self):
        return self._database.fetch_all(
            "SELECT id, username, role, is_active, created_at FROM staff_users ORDER BY username"
        )

    def set_user_active(self, user_id: int, is_active: bool, acting_user_id: int):
        if int(user_id) == int(acting_user_id) and not is_active:
            raise ValueError("You cannot deactivate your own account.")
        with self._database.transaction() as connection:
            with connection.cursor() as cursor:
                if not is_active:
                    cursor.execute(
                        "SELECT COUNT(*) FROM staff_users "
                        "WHERE role = 'admin' AND is_active = TRUE AND id <> %s",
                        (user_id,),
                    )
                    other_admins = cursor.fetchone()[0]
                    cursor.execute(
                        "SELECT role, is_active FROM staff_users WHERE id = %s FOR UPDATE",
                        (user_id,),
                    )
                    current = cursor.fetchone()
                    if current is None:
                        raise ValueError("That user no longer exists.")
                    if current[0] == "admin" and current[1] and other_admins == 0:
                        raise ValueError("The last active admin account cannot be deactivated.")
                cursor.execute(
                    "UPDATE staff_users SET is_active = %s WHERE id = %s",
                    (bool(is_active), user_id),
                )
                if cursor.rowcount != 1:
                    raise ValueError("That user no longer exists.")

    def list_menu_items(self, active_only=True):
        query = (
            "SELECT id, name, category, description, unit_price, is_active "
            "FROM menu_items"
        )
        parameters = ()
        if active_only:
            query += " WHERE is_active = TRUE"
        query += " ORDER BY category, name"
        return self._database.fetch_all(query, parameters)

    def save_menu_item(self, item_id, name, category, description, unit_price, is_active=True):
        name = name.strip()
        category = category.strip() or "General"
        if not name or len(name) > 120:
            raise ValueError("Enter a menu item name no longer than 120 characters.")
        if len(category) > 80:
            raise ValueError("Category must be no longer than 80 characters.")
        if len(description) > 500:
            raise ValueError("Description must be no longer than 500 characters.")
        try:
            unit_price = int(unit_price)
        except (TypeError, ValueError) as exc:
            raise ValueError("Enter the price as a whole number of UGX.") from exc
        if unit_price < 0:
            raise ValueError("Price cannot be negative.")
        with self._database.transaction() as connection:
            with connection.cursor() as cursor:
                if item_id is None:
                    cursor.execute(
                        "INSERT INTO menu_items (name, category, description, unit_price) "
                        "VALUES (%s, %s, %s, %s) RETURNING id",
                        (name, category, description.strip(), unit_price),
                    )
                else:
                    cursor.execute(
                        "UPDATE menu_items SET name = %s, category = %s, description = %s, "
                        "unit_price = %s, is_active = %s WHERE id = %s RETURNING id",
                        (name, category, description.strip(), unit_price, is_active, item_id),
                    )
                row = cursor.fetchone()
                if row is None:
                    raise ValueError("That menu item no longer exists.")
                return row[0]

    def create_order(self, lines, source, customer_name="", table_label=""):
        return self._create_order(lines, source, customer_name, table_label)[0]

    def create_customer_order(
        self, lines, customer_name="", table_label="", request_key=""
    ):
        if not isinstance(request_key, str) or not re.fullmatch(
            r"[A-Za-z0-9_-]{32,64}", request_key
        ):
            raise ValueError("Refresh the menu and submit your order again.")
        return self._create_order(
            lines, "qr", customer_name, table_label, request_key=request_key
        )

    def _create_order(
        self, lines, source, customer_name="", table_label="", request_key=None
    ):
        if source not in ("pos", "qr"):
            raise ValueError("Order source must be POS or QR.")
        quantities = self.normalize_cart(lines)
        ids = list(quantities)
        tracking_token = request_key or (
            secrets.token_urlsafe(32) if source == "qr" else None
        )
        tracking_token_hash = (
            hashlib.sha256(tracking_token.encode("ascii")).hexdigest()
            if tracking_token
            else None
        )
        with self._database.transaction() as connection:
            with connection.cursor() as cursor:
                if request_key:
                    cursor.execute(
                        "SELECT id FROM cafe_orders WHERE tracking_token_hash = %s",
                        (tracking_token_hash,),
                    )
                    existing = cursor.fetchone()
                    if existing is not None:
                        return existing[0], tracking_token
                cursor.execute(
                    "SELECT id, name, unit_price FROM menu_items "
                    "WHERE id = ANY(%s) AND is_active = TRUE FOR SHARE",
                    (ids,),
                )
                items = {row[0]: (row[1], row[2]) for row in cursor.fetchall()}
                if set(items) != set(ids):
                    raise ValueError("One or more selected items are no longer available.")
                cursor.execute(
                    "INSERT INTO cafe_orders "
                    "(source, customer_name, table_label, tracking_token_hash) "
                    "VALUES (%s, %s, %s, %s) "
                    "ON CONFLICT (tracking_token_hash) DO NOTHING "
                    "RETURNING id",
                    (
                        source,
                        customer_name.strip()[:120],
                        table_label.strip()[:40],
                        tracking_token_hash,
                    ),
                )
                inserted = cursor.fetchone()
                if inserted is None:
                    cursor.execute(
                        "SELECT id FROM cafe_orders WHERE tracking_token_hash = %s",
                        (tracking_token_hash,),
                    )
                    existing = cursor.fetchone()
                    if existing is None:
                        raise RuntimeError("The order submission could not be confirmed.")
                    return existing[0], tracking_token
                order_id = inserted[0]
                for item_id, quantity in quantities.items():
                    name, unit_price = items[item_id]
                    cursor.execute(
                        "INSERT INTO order_items "
                        "(order_id, menu_item_id, item_name, quantity, unit_price) "
                        "VALUES (%s, %s, %s, %s, %s)",
                        (order_id, item_id, name, quantity, unit_price),
                    )
        return order_id, tracking_token

    def get_customer_order(self, order_id, tracking_token):
        if not isinstance(tracking_token, str) or not re.fullmatch(
            r"[A-Za-z0-9_-]{32,64}", tracking_token
        ):
            return None
        token_hash = hashlib.sha256(tracking_token.encode("ascii")).hexdigest()
        return self._database.fetch_one(
            """
            SELECT o.id, o.status, o.payment_status, o.customer_name, o.table_label,
                   o.created_at,
                   COALESCE(SUM(i.quantity * i.unit_price), 0) AS total,
                   COALESCE(STRING_AGG(i.quantity || ' x ' || i.item_name, ', '
                                      ORDER BY i.item_name), '') AS items_summary
            FROM cafe_orders o
            LEFT JOIN order_items i ON i.order_id = o.id
            WHERE o.id = %s AND o.tracking_token_hash = %s
            GROUP BY o.id
            """,
            (order_id, token_hash),
        )

    def list_orders(self, limit=100):
        return self._database.fetch_all(
            """
            SELECT o.id, o.status, o.payment_status, o.source, o.customer_name,
                   o.table_label, o.created_at,
                   COALESCE(SUM(i.quantity * i.unit_price), 0) AS total,
                   COALESCE(STRING_AGG(i.quantity || ' x ' || i.item_name, ', '
                                      ORDER BY i.item_name), '') AS items_summary
            FROM cafe_orders o
            LEFT JOIN order_items i ON i.order_id = o.id
            GROUP BY o.id
            ORDER BY o.created_at DESC
            LIMIT %s
            """,
            (max(1, min(int(limit), 500)),),
        )

    @staticmethod
    def _validate_staff_user(staff_user, allowed_roles, action):
        if (
            not isinstance(staff_user, dict)
            or staff_user.get("role") not in allowed_roles
            or not isinstance(staff_user.get("id"), int)
            or isinstance(staff_user.get("id"), bool)
        ):
            raise ValueError("Your account is not authorized to {}.".format(action))

    @classmethod
    def _require_active_staff(cls, cursor, staff_user, allowed_roles, action):
        cls._validate_staff_user(staff_user, allowed_roles, action)
        cursor.execute(
            "SELECT role, is_active FROM staff_users WHERE id = %s FOR SHARE",
            (staff_user["id"],),
        )
        stored_staff = cursor.fetchone()
        if (
            stored_staff is None
            or not stored_staff[1]
            or stored_staff[0] not in allowed_roles
            or stored_staff[0] != staff_user["role"]
        ):
            raise ValueError("Your active staff account cannot {}.".format(action))

    def advance_order(self, order_id: int, staff_user):
        self._validate_staff_user(staff_user, ROLES, "advance orders")
        role = staff_user.get("role") if isinstance(staff_user, dict) else None
        allowed = {
            "kitchen": {"pending": "preparing", "preparing": "ready"},
            "cashier": {"pending": "preparing", "preparing": "ready", "ready": "completed"},
            "admin": {"pending": "preparing", "preparing": "ready", "ready": "completed"},
        }
        with self._database.transaction() as connection:
            with connection.cursor() as cursor:
                self._require_active_staff(
                    cursor, staff_user, ROLES, "advance orders"
                )
                cursor.execute(
                    "SELECT status, payment_status FROM cafe_orders WHERE id = %s FOR UPDATE",
                    (order_id,),
                )
                row = cursor.fetchone()
                if row is None:
                    raise ValueError("That order no longer exists.")
                next_status = allowed.get(role, {}).get(row[0])
                if next_status is None:
                    raise ValueError("Your role cannot advance this order from its current status.")
                if next_status == "completed" and row[1] != "paid":
                    raise ValueError("Record payment before completing this order.")
                cursor.execute(
                    "UPDATE cafe_orders SET status = %s WHERE id = %s",
                    (next_status, order_id),
                )
        return next_status

    def cancel_order(self, order_id: int, staff_user):
        allowed_roles = ("admin", "cashier")
        self._validate_staff_user(staff_user, allowed_roles, "cancel orders")
        with self._database.transaction() as connection:
            with connection.cursor() as cursor:
                self._require_active_staff(
                    cursor, staff_user, allowed_roles, "cancel orders"
                )
                cursor.execute(
                    "SELECT status, payment_status FROM cafe_orders WHERE id = %s FOR UPDATE",
                    (order_id,),
                )
                order = cursor.fetchone()
                if order is None:
                    raise ValueError("That order no longer exists.")
                if order[0] in ("completed", "cancelled"):
                    raise ValueError("A completed or cancelled order cannot be cancelled.")
                if order[1] == "paid":
                    raise ValueError(
                        "A paid order cannot be cancelled here. Follow the cafe's refund process."
                    )
                cursor.execute(
                    "UPDATE cafe_orders SET status = 'cancelled' WHERE id = %s",
                    (order_id,),
                )

    def record_payment(self, order_id: int, method: str, staff_user):
        if not isinstance(staff_user, dict) or staff_user.get("role") not in (
            "admin",
            "cashier",
        ):
            raise ValueError("Only admin or cashier staff can record payments.")
        if not isinstance(staff_user.get("id"), int) or isinstance(
            staff_user.get("id"), bool
        ):
            raise ValueError("Sign in again before recording a payment.")
        if not isinstance(method, str) or method.strip().lower() not in PAYMENT_METHODS:
            raise ValueError("Choose cash, card, or other.")
        method = method.strip().lower()
        with self._database.transaction() as connection:
            with connection.cursor() as cursor:
                self._require_active_staff(
                    cursor, staff_user, ("admin", "cashier"), "record payments"
                )
                cursor.execute(
                    "SELECT status, payment_status FROM cafe_orders WHERE id = %s FOR UPDATE",
                    (order_id,),
                )
                order = cursor.fetchone()
                if order is None:
                    raise ValueError("That order no longer exists.")
                if order[0] == "cancelled":
                    raise ValueError("A cancelled order cannot be paid.")
                if order[1] == "paid":
                    raise ValueError("This order has already been paid.")
                cursor.execute(
                    "SELECT COALESCE(SUM(quantity * unit_price), 0) "
                    "FROM order_items WHERE order_id = %s",
                    (order_id,),
                )
                amount = cursor.fetchone()[0]
                cursor.execute(
                    "INSERT INTO payments (order_id, amount, method, recorded_by) "
                    "VALUES (%s, %s, %s, %s)",
                    (order_id, amount, method, staff_user["id"]),
                )
                cursor.execute(
                    "UPDATE cafe_orders SET payment_status = 'paid' WHERE id = %s",
                    (order_id,),
                )
        return amount
