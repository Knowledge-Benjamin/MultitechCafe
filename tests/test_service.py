import unittest
from unittest.mock import patch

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


if __name__ == "__main__":
    unittest.main()
