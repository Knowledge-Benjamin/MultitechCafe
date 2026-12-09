import os
from dataclasses import dataclass
from pathlib import Path


def _load_local_env() -> None:
    env_file = Path(".env")
    if not env_file.is_file():
        return
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("\"'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass(frozen=True)
class Settings:
    database_url: str
    database_host: str
    database_port: int
    database_name: str
    database_user: str
    database_password: str
    web_host: str
    web_port: int
    public_menu_url: str

    @classmethod
    def from_environment(cls) -> "Settings":
        _load_local_env()
        try:
            database_port = int(os.getenv("PGPORT", "5432"))
            web_port = int(os.getenv("CAFE_WEB_PORT", "8765"))
        except ValueError as exc:
            raise ValueError("PGPORT and CAFE_WEB_PORT must be valid port numbers.") from exc
        if not 1 <= database_port <= 65535 or not 1 <= web_port <= 65535:
            raise ValueError("PGPORT and CAFE_WEB_PORT must be between 1 and 65535.")
        return cls(
            database_url=os.getenv("DATABASE_URL", "").strip(),
            database_host=os.getenv("PGHOST", "localhost"),
            database_port=database_port,
            database_name=os.getenv("PGDATABASE", "multitech_cafe"),
            database_user=os.getenv("PGUSER", "postgres"),
            database_password=os.getenv("PGPASSWORD", ""),
            web_host=os.getenv("CAFE_WEB_HOST", "0.0.0.0"),
            web_port=web_port,
            public_menu_url=os.getenv("CAFE_PUBLIC_MENU_URL", ""),
        )
