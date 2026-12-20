"""Инициализация PostgreSQL по SQL-файлу. По запросу переносим существующую SQLite."""
import argparse
from contextlib import closing
from pathlib import Path
import sqlite3

import shutil
from app import db

TABLES = {
    "shelters": "id name city",
    "pets": "id name species age description shelter_id photo interests goal created_at",
    "donations": "id donor_name comment amount pet_id created_at",
    "expenses": "id category title amount pet_id created_at",
}
PHOTO_NAMES = {"barsik", "rex", "luna", "sharik", "musya", "bonya", "pushok", "naida"}


def read_old(source):
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as old:
        old.execute("BEGIN")
        if old.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("В исходной SQLite нарушены связи между записями.")
        rows = {}
        for table, names in TABLES.items():
            cols = names.split()
            batch = []
            for row in old.execute(f"SELECT {', '.join(cols)} FROM {table} ORDER BY id"):
                record = dict(zip(cols, row))
                if table == "pets":
                    photo = record["photo"]
                    if photo in {f"/media/pets/{stem}.jpg" for stem in PHOTO_NAMES}:
                        photo = photo[:-4] + ".webp"
                    path = (db.ROOT / photo.lstrip("/")).resolve()
                    if photo.startswith("/media/uploads/") and not path.exists():
                        # Импортируем только один файл с допустимым расширением внутри uploads.
                        filename = photo.removeprefix("/media/uploads/")
                        old_uploads = (source.parent / "uploads" if source.parent.name != "data"
                                       else source.parent.parent / "media" / "uploads")
                        old_file = (old_uploads / filename).resolve()
                        if (filename == Path(filename).name and old_file.is_file()
                                and old_file.is_relative_to(old_uploads.resolve())
                                and path.parent == (db.MEDIA / "uploads").resolve()
                                and path.suffix.lower() in {".jpg",".jpeg",".webp",".png"}):
                            path.parent.mkdir(parents=True, exist_ok=True)
                            with old_file.open("rb") as original, path.open("xb") as target:
                                shutil.copyfileobj(original, target)
                    if not photo.startswith("/media/") or not path.is_relative_to(db.MEDIA.resolve()) or not path.is_file():
                        raise ValueError(f"Скопируйте недостающее фото для питомца {record['id']} в app/media.")
                    record["photo"] = photo
                batch.append(tuple(record.values()))
            rows[table] = batch
    return rows


def main():
    from psycopg import sql
    parser = argparse.ArgumentParser()
    parser.add_argument("--auto", action="store_true")
    parser.add_argument("--from-sqlite", type=Path, help="Вместо учебного набора перенести данные из SQLite в пустую БД")
    args = parser.parse_args()
    if args.auto and Path("/import/demo.db").is_file():
        args.from_sqlite = Path("/import/demo.db")
    script = (db.ROOT.parent / "sql" / "01_pawworld.sql").read_text(encoding="utf-8")
    schema, seed = script.split("LOCK TABLE shelters,", 1)
    # Управление транзакцией выполняет psycopg. В DBeaver те же границы задаёт сам SQL.
    schema = schema.replace("BEGIN;","",1)
    with db.connect() as conn:
        if conn.info.dbname != "pawworld":
            raise SystemExit("Для этой сборки укажите PGDATABASE=pawworld.")
        conn.execute("SELECT pg_advisory_xact_lock(47221271)")
        conn.execute(schema, prepare=False)
        if args.auto and conn.execute("SELECT 1 FROM shelters LIMIT 1").fetchone():
            print("Существующая PostgreSQL pawworld. Данные сохранены.")
            return
        if args.from_sqlite is None:
            conn.execute("LOCK TABLE shelters," + seed.split("COMMIT;",1)[0])
        else:
            conn.execute("LOCK TABLE shelters, pets, donations, expenses IN SHARE ROW EXCLUSIVE MODE")
            for table in TABLES:
                if conn.execute(sql.SQL("SELECT 1 FROM {} LIMIT 1").format(sql.Identifier(table))).fetchone():
                    raise RuntimeError("Целевые таблицы должны быть пустыми. Перенос отменён.")
            tables = read_old(args.from_sqlite)
            if not tables["shelters"]:
                raise RuntimeError("Архив SQLite не содержит приютов. Проверьте источник.")
            for table, batch in tables.items():
                if not batch:
                    continue
                columns = TABLES[table].split()
                insert = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                    sql.Identifier(table), sql.SQL(",").join(map(sql.Identifier, columns)),
                    sql.SQL(",").join([sql.Placeholder()] * len(columns)),
                )
                with conn.cursor() as cur:
                    cur.executemany(insert, batch)
                conn.execute("SELECT setval(pg_get_serial_sequence(%s, 'id'), %s, true)",
                             (table, max(1, max(row[0] for row in batch))))
        for table in TABLES:
            n = conn.execute(sql.SQL("SELECT COUNT(*) AS n FROM {}").format(sql.Identifier(table))).fetchone()["n"]
            print(table, n)
    print("PostgreSQL: pawworld OK")


if __name__ == "__main__":
    main()
