import unittest
from unittest.mock import MagicMock, patch
import hashlib

from multitech_cafe.config import Settings
from multitech_cafe.service import CafeService


class CafeServiceTests(unittest.TestCase):
    def test_settings_accept_database_url(self):
        with patch.dict(
            "os.environ",
            {"DATABASE_URL": "postgresql://example:secret@db.example/neondb?sslmode=require"},
        ):
            settings = Settings.from_environment()
        self.assertEqual(
            settings.database_url,
            "postgresql://example:secret@db.example/neondb?sslmode=require",
        )

    def test_password_hash_verifies_without_storing_plaintext(self):
        password = "CafePassphrase123"
        stored = CafeService.hash_password(password)

        self.assertNotIn(password, stored)
        self.assertTrue(CafeService.verify_password(password, stored))
        self.assertFalse(CafeService.verify_password("wrong-password", stored))

    def test_password_hash_rejects_short_passwords(self):
        with self.assertRaisesRegex(ValueError, "at least 10"):
            CafeService.hash_password("short")

    def test_normalize_cart_merges_duplicate_items(self):
        self.assertEqual(
            CafeService.normalize_cart([(3, 2), (3, 1), (8, 4)]),
            {3: 3, 8: 4},
        )

    def test_normalize_cart_rejects_empty_and_invalid_quantities(self):
        with self.assertRaisesRegex(ValueError, "at least one"):
            CafeService.normalize_cart([])
        with self.assertRaisesRegex(ValueError, "between 1 and 99"):
            CafeService.normalize_cart([(1, 0)])
        with self.assertRaisesRegex(ValueError, "cannot exceed 99"):
            CafeService.normalize_cart([(1, 60), (1, 40)])

    def test_customer_order_requires_a_valid_tracking_key(self):
        service = CafeService(database=None)
        with self.assertRaisesRegex(ValueError, "Refresh the menu"):
            service.create_customer_order(
                [(1, 1)], request_key="guessable-order-id"
            )

    def test_payment_requires_an_authorized_staff_identity_and_method(self):
        service = CafeService(database=None)
        with self.assertRaisesRegex(ValueError, "Only admin or cashier"):
            service.record_payment(1, "cash", {"id": 1, "role": "kitchen"})
        with self.assertRaisesRegex(ValueError, "Sign in again"):
            service.record_payment(1, "cash", {"role": "cashier"})
        with self.assertRaisesRegex(ValueError, "Choose cash, card, or other"):
            service.record_payment(1, "wire", {"id": 1, "role": "cashier"})

    def test_customer_order_reuses_order_and_tracking_key_after_a_retry(self):
        database = MagicMock()
        connection = MagicMock()
        cursor = MagicMock()
        database.transaction.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.side_effect = [None, (42,), (42,)]
        cursor.fetchall.return_value = [(7, "Coffee", 5000)]
        service = CafeService(database)
        token = "A" * 32

        self.assertEqual(
            service.create_customer_order([(7, 1)], request_key=token),
            (42, token),
        )
        self.assertEqual(
            service.create_customer_order([(7, 1)], request_key=token),
            (42, token),
        )
        order_inserts = [
            call
            for call in cursor.execute.call_args_list
            if call.args[0].startswith("INSERT INTO cafe_orders")
        ]
        self.assertEqual(len(order_inserts), 1)
        self.assertEqual(
            order_inserts[0].args[1][3],
            hashlib.sha256(token.encode("ascii")).hexdigest(),
        )

    def test_payment_revalidates_active_staff_identity_in_database(self):
        database = MagicMock()
        connection = MagicMock()
        cursor = MagicMock()
        database.transaction.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.return_value = ("kitchen", True)

        with self.assertRaisesRegex(ValueError, "active staff account cannot record"):
            CafeService(database).record_payment(
                42, "cash", {"id": 9, "role": "cashier"}
            )
        cursor.execute.assert_called_once_with(
            "SELECT role, is_active FROM staff_users WHERE id = %s FOR SHARE",
            (9,),
        )

    def test_payment_records_the_database_total_and_normalized_method(self):
        database = MagicMock()
        connection = MagicMock()
        cursor = MagicMock()
        database.transaction.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.side_effect = [
            ("cashier", True),
            ("ready", "unpaid"),
            (12500,),
        ]

        amount = CafeService(database).record_payment(
            42, " CASH ", {"id": 9, "role": "cashier"}
        )

        self.assertEqual(amount, 12500)
        calls = cursor.execute.call_args_list
        self.assertIn("FOR UPDATE", calls[1].args[0])
        self.assertEqual(calls[3].args[1], (42, 12500, "cash", 9))
        self.assertIn("payment_status = 'paid'", calls[4].args[0])

    def test_order_advancement_revalidates_active_staff_and_role(self):
        database = MagicMock()
        connection = MagicMock()
        cursor = MagicMock()
        database.transaction.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.side_effect = [("kitchen", True), ("pending", "unpaid")]

        result = CafeService(database).advance_order(
            42, {"id": 9, "role": "kitchen"}
        )

        self.assertEqual(result, "preparing")
        calls = cursor.execute.call_args_list
        self.assertEqual(
            calls[0].args[0],
            "SELECT role, is_active FROM staff_users WHERE id = %s FOR SHARE",
        )
        self.assertEqual(calls[1].args[1], (42,))
        self.assertEqual(calls[2].args[1], ("preparing", 42))

    def test_deactivated_staff_cannot_advance_an_order(self):
        database = MagicMock()
        connection = MagicMock()
        cursor = MagicMock()
        database.transaction.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.return_value = ("cashier", False)

        with self.assertRaisesRegex(ValueError, "active staff account"):
            CafeService(database).advance_order(
                42, {"id": 9, "role": "cashier"}
            )
        self.assertEqual(cursor.execute.call_count, 1)

    def test_unpaid_order_can_be_cancelled_by_admin_or_cashier(self):
        database = MagicMock()
        connection = MagicMock()
        cursor = MagicMock()
        database.transaction.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.side_effect = [("admin", True), ("preparing", "unpaid")]

        CafeService(database).cancel_order(42, {"id": 9, "role": "admin"})

        calls = cursor.execute.call_args_list
        self.assertIn("FOR UPDATE", calls[1].args[0])
        self.assertEqual(calls[2].args[1], (42,))
        self.assertIn("status = 'cancelled'", calls[2].args[0])

    def test_paid_order_cannot_be_cancelled_or_marked_unpaid(self):
        database = MagicMock()
        connection = MagicMock()
        cursor = MagicMock()
        database.transaction.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.side_effect = [("cashier", True), ("ready", "paid")]

        with self.assertRaisesRegex(ValueError, "paid order cannot be cancelled"):
            CafeService(database).cancel_order(42, {"id": 9, "role": "cashier"})
        self.assertEqual(cursor.execute.call_count, 2)

    def test_kitchen_cannot_cancel_order(self):
        with self.assertRaisesRegex(ValueError, "not authorized to cancel"):
            CafeService(database=None).cancel_order(
                42, {"id": 9, "role": "kitchen"}
            )

    def test_customer_status_lookup_hashes_private_tracking_key(self):
        database = MagicMock()
        token = "B" * 32

        CafeService(database).get_customer_order(42, token)

        self.assertEqual(
            database.fetch_one.call_args.args[1],
            (42, hashlib.sha256(token.encode("ascii")).hexdigest()),
        )
        database.fetch_one.reset_mock()
        self.assertIsNone(CafeService(database).get_customer_order(42, "invalid"))
        database.fetch_one.assert_not_called()


if __name__ == "__main__":
    unittest.main()
