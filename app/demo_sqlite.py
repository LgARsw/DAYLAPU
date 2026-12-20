"""Резервное локальное демо и изолированные тесты. В режиме PostgreSQL не импортируется."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS shelters (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    city TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pets (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    species TEXT NOT NULL,
    age TEXT NOT NULL,
    description TEXT NOT NULL,
    shelter_id INTEGER NOT NULL REFERENCES shelters(id),
    photo TEXT NOT NULL,
    interests INTEGER NOT NULL DEFAULT 0 CHECK (interests >= 0),
    goal INTEGER NOT NULL DEFAULT 0 CHECK (goal >= 0),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS donations (
    id INTEGER PRIMARY KEY,
    donor_name TEXT NOT NULL,
    comment TEXT NOT NULL DEFAULT '',
    amount INTEGER NOT NULL CHECK (amount > 0),
    pet_id INTEGER REFERENCES pets(id),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY,
    category TEXT NOT NULL,
    title TEXT NOT NULL,
    amount INTEGER NOT NULL CHECK (amount > 0),
    pet_id INTEGER REFERENCES pets(id),
    created_at TEXT NOT NULL
);
"""


def _ago(days: int, hour: int = 12) -> str:
    moment = datetime(2026, 12, 20, hour, 0, tzinfo=timezone.utc) - timedelta(days=days)
    return moment.isoformat(timespec="minutes")


SHELTERS = [
    ("Приют «Лапа помощи»", "Минск"),
    ("Приют «Дом для хвоста»", "Минск"),
    ("Группа «Тёплый нос»", "Минск"),
]

PETS = [
    {
        "name": "Барсик",
        "species": "cat",
        "age": "2 года",
        "description": "Рыжий и смотрит прямо в глаза. Пришёл с улицы, привит, лоток знает. Ищет дом, где можно сидеть рядом с людьми.",
        "shelter": "Приют «Лапа помощи»",
        "photo": "/media/pets/barsik.webp",
        "interests": 2,
        "goal": 200,
        "created_at": _ago(18, 10),
    },
    {
        "name": "Рекс",
        "species": "dog",
        "age": "4 года",
        "description": "Крупный и светлый, спокойно ждёт команду. Знает «сидеть» и «дай лапу». Нужна семья, которая гуляет каждый день.",
        "shelter": "Приют «Дом для хвоста»",
        "photo": "/media/pets/rex.webp",
        "interests": 3,
        "goal": 250,
        "created_at": _ago(16, 11),
    },
    {
        "name": "Луна",
        "species": "cat",
        "age": "2 года",
        "description": "Полосатая, с зелёными глазами. Ухо уже вылечили — этот расход есть в честном отчёте. Людей не боится.",
        "shelter": "Приют «Лапа помощи»",
        "photo": "/media/pets/luna.webp",
        "interests": 0,
        "goal": 150,
        "created_at": _ago(12, 15),
    },
    {
        "name": "Шарик",
        "species": "dog",
        "age": "10 месяцев",
        "description": "Молодой и золотистый, с прогулки тащит всё, что найдёт. Добрый и энергичный: нужен дом с терпением к щенячьим привычкам.",
        "shelter": "Приют «Дом для хвоста»",
        "photo": "/media/pets/sharik.webp",
        "interests": 1,
        "goal": 180,
        "created_at": _ago(9, 9),
    },
    {
        "name": "Муся",
        "species": "cat",
        "age": "5 лет",
        "description": "Белая мордочка и привычка протягивать лапу. Стерилизована, к лотку приучена. Собак в доме лучше не держать.",
        "shelter": "Приют «Лапа помощи»",
        "photo": "/media/pets/musya.webp",
        "interests": 1,
        "goal": 160,
        "created_at": _ago(8, 14),
    },
    {
        "name": "Боня",
        "species": "dog",
        "age": "1 год",
        "description": "Уши в разлёт и настроение всегда «пойдём». Прививку сделали за счёт пожертвований. Нужны движение и компания.",
        "shelter": "Приют «Дом для хвоста»",
        "photo": "/media/pets/bonya.webp",
        "interests": 0,
        "goal": 120,
        "created_at": _ago(6, 13),
    },
    {
        "name": "Пушок",
        "species": "other",
        "age": "1 год",
        "description": "Белый кролик, живёт в вольере. Ест сено — эта покупка тоже есть в отчёте. Ищет спокойный дом без собак.",
        "shelter": "Группа «Тёплый нос»",
        "photo": "/media/pets/pushok.webp",
        "interests": 0,
        "goal": 100,
        "created_at": _ago(4, 16),
    },
    {
        "name": "Найда",
        "species": "dog",
        "age": "3 года",
        "description": "Чёрно-белая, нашли в городе. К людям идёт сама, резких звуков пока пугается. Нужен терпеливый дом.",
        "shelter": "Группа «Тёплый нос»",
        "photo": "/media/pets/naida.webp",
        "interests": 0,
        "goal": 200,
        "created_at": _ago(2, 18),
    },
]


def _seed(conn: sqlite3.Connection) -> None:
    conn.executemany("INSERT INTO shelters (name, city) VALUES (?, ?)", SHELTERS)
    shelters = {
        row["name"]: row["id"]
        for row in conn.execute("SELECT id, name FROM shelters")
    }
    pet_ids = {}
    for pet in PETS:
        cursor = conn.execute(
            """
            INSERT INTO pets (name, species, age, description, shelter_id, photo, interests, goal, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                pet["name"],
                pet["species"],
                pet["age"],
                pet["description"],
                shelters[pet["shelter"]],
                pet["photo"],
                pet["interests"],
                pet["goal"],
                pet["created_at"],
            ),
        )
        pet_ids[pet["name"]] = cursor.lastrowid

    donations = [
        ("Марина", "На корм", 50, None, _ago(7, 11)),
        ("Игорь", "На лечение уха", 100, "Луна", _ago(6, 19)),
        ("Аноним", "Держитесь", 30, None, _ago(5, 8)),
        ("Ольга", "На прививку", 80, "Боня", _ago(4, 12)),
        ("Павел", "На осмотр", 40, "Найда", _ago(3, 17)),
        ("Света", "Спасибо, что вы есть", 70, None, _ago(2, 15)),
        ("Артём", "На корм большой собаке", 50, "Рекс", _ago(1, 10)),
    ]
    conn.executemany(
        """
        INSERT INTO donations (donor_name, comment, amount, pet_id, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        [
            (name, comment, amount, pet_ids.get(pet) if pet else None, created)
            for name, comment, amount, pet, created in donations
        ],
    )

    expenses = [
        ("food", "Корм для собак", 120, None, _ago(7, 9)),
        ("food", "Корм для кошек", 90, None, _ago(6, 9)),
        ("treatment", "Лечение уха Луны", 80, "Луна", _ago(6, 18)),
        ("treatment", "Вакцинация Бони", 40, "Боня", _ago(4, 11)),
        ("treatment", "Осмотр Найды", 40, "Найда", _ago(3, 16)),
        ("care", "Сено и наполнитель для Пушка", 30, "Пушок", _ago(4, 15)),
    ]
    conn.executemany(
        """
        INSERT INTO expenses (category, title, amount, pet_id, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        [
            (category, title, amount, pet_ids.get(pet) if pet else None, created)
            for category, title, amount, pet, created in expenses
        ],
    )


class DemoConnection(sqlite3.Connection):
    def execute(self, sql, parameters=()):
        # Адаптация только для запросов этого демо. SQLite 3.35+ поддерживает RETURNING.
        if " ILIKE " in sql:
            for field in ("p.name", "s.name", "p.description"):
                sql = sql.replace(field + " ILIKE %s", "fold(" + field + ") LIKE fold(%s)")
        return super().execute(sql.replace("%s", "?"), parameters)


@contextmanager
def connect_demo(path: Path):
    conn = sqlite3.connect(path, factory=DemoConnection)
    try:
        conn.row_factory = sqlite3.Row
        conn.create_function("fold", 1, str.casefold)
        conn.execute("PRAGMA foreign_keys = ON")
        with conn:
            yield conn
    finally:
        conn.close()


def init_demo(path: Path):
    if sqlite3.sqlite_version_info < (3, 35):
        raise RuntimeError("Для демо нужна SQLite 3.35 или новее.")
    path.parent.mkdir(exist_ok=True, parents=True)
    with connect_demo(path) as conn:
        conn.executescript(SCHEMA)
        if not conn.execute("SELECT 1 FROM shelters LIMIT 1").fetchone():
            _seed(conn)
