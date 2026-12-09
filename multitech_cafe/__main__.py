import argparse
import getpass
import logging
import sys
import tkinter as tk
from tkinter import messagebox

from .config import Settings
from .database import PostgresDatabase
from .service import CafeService
from .ui import CafeApp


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
    logging.basicConfig(
        filename="multitech_cafe.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    settings = Settings.from_environment()
    database = PostgresDatabase(settings)
    service = CafeService(database)
    try:
        if args.command == "check-db":
            database_name, database_user = database.check_connection()
            print(
                "Connected to PostgreSQL database '{}' as '{}'.".format(
                    database_name, database_user
                )
            )
            return 0
        database.initialize_schema()
        if args.command == "create-admin":
            _create_first_admin(service)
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
        root.mainloop()
    except Exception as exc:
        logging.exception("The POS could not start.")
        messagebox.showerror("Multitech Cafe POS", str(exc), parent=root)
        root.destroy()
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
