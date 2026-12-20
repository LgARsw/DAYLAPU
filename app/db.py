"""Единственная рабочая БД — PostgreSQL."""
import os
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
MEDIA = ROOT / "media"
load_dotenv(ROOT.parent / ".env")
ENGINE = "postgresql"
SPECIES = {"dog": "Собака", "cat": "Кошка", "other": "Другое"}
CATEGORIES = {"food": "Корм", "treatment": "Лечение", "care": "Уход"}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect():
    import psycopg
    from psycopg.rows import dict_row

    # PGUSER, PGPASSWORD, PGHOST и PGPORT читает libpq из окружения.
    options = {}
    if os.getenv("PGPASSWORD_FILE"):
        options["password"] = Path(os.environ["PGPASSWORD_FILE"]).read_text().strip()
    return psycopg.connect(
        **options,
        dbname=os.getenv("PGDATABASE") or "pawworld",
        row_factory=dict_row, connect_timeout=5, options="-c search_path=public",
    )


def init_db() -> None:
    (MEDIA / "uploads").mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        for table in ("shelters", "pets", "donations", "expenses"):
            if conn.execute("SELECT to_regclass(%s) AS t", (table,)).fetchone()["t"] is None:
                raise RuntimeError(
                    f"Нет таблицы {table}. Выполни sql/01_pawworld.sql в DBeaver в базе pawworld."
                )
        # Миграция только восьми встроенных путей при повторном запуске старого демо.
        for stem in ("barsik", "rex", "luna", "sharik", "musya", "bonya", "pushok", "naida"):
            conn.execute("UPDATE pets SET photo=%s WHERE photo=%s",
                         (f"/media/pets/{stem}.webp", f"/media/pets/{stem}.jpg"))
