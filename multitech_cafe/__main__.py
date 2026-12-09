import argparse
import getpass
import logging
import sys
import tkinter as tk
from tkinter import messagebox
from logging.handlers import RotatingFileHandler

from .config import Settings
from .database import PostgresDatabase
from .service import CafeService
from .ui import CafeApp


def _configure_logging():
    formatter = logging.Formatter(
        "%(asctime)s %(levelname)-8s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    file_handler = RotatingFileHandler(
        "multitech_cafe.log",
        maxBytes=2_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    logging.basicConfig(
        level=logging.INFO,
        handlers=(console_handler, file_handler),
        force=True,
    )


def _create_first_admin(service):
    users = service.list_users()
    if any(user["role"] == "admin" and user["is_active"] for user in users):
        raise RuntimeError(
            "An active admin already exists. Admins can add staff from the Staff & Access tab."
        )
    username = input("Admin username: ").strip()
    password = getpass.getpass("Admin password (at least 10 characters): ")
    confirmation = getpass.getpass("Confirm password: ")
    if password != confirmation:
        raise ValueError("The passwords did not match.")
    service.create_user(username, password, "admin")
    print("Admin account created. Start the app with: python -m multitech_cafe")


def main():
    parser = argparse.ArgumentParser(description="Multitech Cafe POS")
    parser.add_argument(
        "command",
        nargs="?",
        choices=("create-admin", "check-db"),
        help="Create the first admin, check the database connection, or launch the POS.",
    )
    args = parser.parse_args()
    _configure_logging()
    logger = logging.getLogger(__name__)
    settings = Settings.from_environment()
    logger.info(
        "Starting Multitech Cafe POS; database mode: %s.",
        "Neon PostgreSQL" if settings.database_url else "local PostgreSQL",
    )
    database = PostgresDatabase(settings)
    service = CafeService(database)
    try:
        if args.command == "check-db":
            database_name, database_user = database.check_connection()
            logger.info(
                "Database connection verified (database=%s, user=%s).",
                database_name,
                database_user,
            )
            print(
                "Connected to PostgreSQL database '{}' as '{}'.".format(
                    database_name, database_user
                )
            )
            return 0
        database.initialize_schema()
        if args.command == "create-admin":
            _create_first_admin(service)
            logger.info("First admin account created.")
            return 0
    except Exception as exc:
        logging.exception("Application startup failed.")
        if isinstance(exc, (ValueError, RuntimeError)):
            print(str(exc), file=sys.stderr)
        else:
            if settings.database_url:
                print(
                    "Could not connect using DATABASE_URL. Check the Neon project, "
                    "network access, and the rotated connection string in .env.",
                    file=sys.stderr,
                )
            else:
                print(
                    "Could not connect to PostgreSQL or initialize the app. "
                    "Start PostgreSQL, create the '{}' database, and check PGHOST, "
                    "PGPORT, PGUSER, and PGPASSWORD in .env.".format(settings.database_name),
                    file=sys.stderr,
                )
        return 1

    root = tk.Tk()
    try:
        CafeApp(root, service, settings)
        logger.info("POS window started.")
        root.mainloop()
    except Exception as exc:
        logging.exception("The POS could not start.")
        messagebox.showerror("Multitech Cafe POS", str(exc), parent=root)
        root.destroy()
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
