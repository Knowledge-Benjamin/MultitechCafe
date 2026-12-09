import unittest
from unittest.mock import MagicMock, patch

from multitech_cafe.config import Settings
from multitech_cafe.database import PostgresDatabase


class PostgresDatabaseTests(unittest.TestCase):
    def test_check_connection_uses_database_url_without_printing_it(self):
        database_url = "postgresql://sample:placeholder@db.example/neondb?sslmode=require"
        settings = Settings(
            database_url=database_url,
            database_host="localhost",
            database_port=5432,
            database_name="multitech_cafe",
            database_user="postgres",
            database_password="",
            web_host="0.0.0.0",
            web_port=8765,
            public_menu_url="",
        )
        database = PostgresDatabase(settings)
        connection = MagicMock()
        connection.cursor.return_value.__enter__.return_value.fetchone.return_value = (
            "neondb",
            "neondb_owner",
        )

        with patch(
            "multitech_cafe.database.psycopg2.connect", return_value=connection
        ) as connect:
            self.assertEqual(database.check_connection(), ("neondb", "neondb_owner"))

        connect.assert_called_once_with(database_url, connect_timeout=30)
        connection.commit.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
