"""Дай Лапу: каталог, интерес, пожертвования и честный отчёт."""

import logging
import re
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.ai_routes import router as ai_router
from app import llm
from app.db import ENGINE, CATEGORIES, MEDIA, SPECIES, connect, init_db, now_iso

logger = logging.getLogger("daylapu")
ROOT = Path(__file__).resolve().parent
MAX_PHOTO = 5 * 1024 * 1024

PET_SELECT = """
SELECT
    p.id, p.name, p.species, p.age, p.description, p.photo,
    p.interests, p.goal, p.created_at,
    s.id AS shelter_id, s.name AS shelter_name, s.city AS shelter_city,
    COALESCE((SELECT SUM(d.amount) FROM donations d WHERE d.pet_id = p.id), 0) AS raised
FROM pets p
JOIN shelters s ON s.id = p.shelter_id
"""


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Дай Лапу", lifespan=lifespan)
app.include_router(ai_router)


def fail(status: int, error: str, fields: dict | None = None) -> JSONResponse:
    body = {"error": error}
    if fields:
        body["fields"] = fields
    return JSONResponse(status_code=status, content=body)


def clean(value: str | None) -> str:
    return " ".join((value or "").replace("\x00", "").split())


def clean_text(value: str | None) -> str:
    text = (value or "").replace("\x00", "").strip()
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def like_pattern(query: str) -> str:
    escaped = query.replace("!", "!!").replace("%", "!%").replace("_", "!_")
    return f"%{escaped}%"


def parse_positive_int(value) -> int | None:
    if isinstance(value, bool) or isinstance(value, float):
        return None
    if isinstance(value, int):
        return value if 0 <= value <= 2147483647 else None
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,10}", value.strip()):
        number = int(value.strip())
        return number if number <= 2147483647 else None
    return None


def image_extension(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if len(data) >= 12 and data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return ".webp"
    return None


def pet_json(row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "species": row["species"],
        "species_label": SPECIES.get(row["species"], "Питомец"),
        "age": row["age"],
        "description": row["description"],
        "photo_url": row["photo"],
        "interests": row["interests"],
        "goal": row["goal"],
        "raised": row["raised"],
        "shelter": {
            "id": row["shelter_id"],
            "name": row["shelter_name"],
            "city": row["shelter_city"],
        },
    }


def fetch_pet(conn, pet_id: int):
    return conn.execute(PET_SELECT + " WHERE p.id = %s", (pet_id,)).fetchone()


def report_payload(conn) -> dict:
    collected = conn.execute("SELECT COALESCE(SUM(amount), 0) AS s FROM donations").fetchone()["s"]
    spent = conn.execute("SELECT COALESCE(SUM(amount), 0) AS s FROM expenses").fetchone()["s"]
    grouped = {
        row["category"]: row["amount"]
        for row in conn.execute(
            "SELECT category, COALESCE(SUM(amount), 0) AS amount FROM expenses GROUP BY category"
        )
    }
    donations = [
        {
            "id": row["id"],
            "donor_name": row["donor_name"],
            "comment": row["comment"],
            "amount": row["amount"],
            "pet_id": row["pet_id"],
            "pet_name": row["pet_name"],
            "created_at": row["created_at"],
        }
        for row in conn.execute(
            """
            SELECT d.id, d.donor_name, d.comment, d.amount, d.pet_id, d.created_at, p.name AS pet_name
            FROM donations d
            LEFT JOIN pets p ON p.id = d.pet_id
            ORDER BY d.id DESC
            LIMIT 30
            """
        )
    ]
    expenses = [
        {
            "id": row["id"],
            "category": row["category"],
            "category_label": CATEGORIES.get(row["category"], row["category"]),
            "title": row["title"],
            "amount": row["amount"],
            "pet_id": row["pet_id"],
            "pet_name": row["pet_name"],
            "created_at": row["created_at"],
        }
        for row in conn.execute(
            """
            SELECT e.id, e.category, e.title, e.amount, e.pet_id, e.created_at, p.name AS pet_name
            FROM expenses e
            LEFT JOIN pets p ON p.id = e.pet_id
            ORDER BY e.id DESC
            """
        )
    ]
    return {
        "collected": collected,
        "spent": spent,
        "balance": collected - spent,
        "by_category": [
            {"category": key, "label": label, "amount": grouped.get(key, 0)}
            for key, label in CATEGORIES.items()
        ],
        "donations": donations,
        "expenses": expenses,
    }


@app.exception_handler(RequestValidationError)
async def validation_error(_request: Request, _exc: RequestValidationError):
    return fail(422, "Проверьте поля формы")


@app.exception_handler(Exception)
async def unhandled(_request: Request, exc: Exception):
    logger.exception("unhandled error: %s", exc)
    return fail(500, "Что-то пошло не так. Попробуйте ещё раз.")


@app.get("/api/health")
def health():
    try:
        with connect() as conn:
            conn.execute("SELECT 1 FROM pets LIMIT 1").fetchone()
    except Exception:
        return fail(503, "Нет подключения к базе данных")
    return {"ok": True, "database": ENGINE, "llm_configured": llm.settings() is not None}


@app.get("/api/shelters")
def list_shelters():
    with connect() as conn:
        rows = conn.execute("SELECT id, name, city FROM shelters ORDER BY id").fetchall()
    return [{"id": row["id"], "name": row["name"], "city": row["city"]} for row in rows]


@app.get("/api/pets")
def list_pets(species: str = "", q: str = ""):
    species = species.strip()
    query = clean(q)
    if species and species not in SPECIES:
        return fail(400, "Неизвестный вид", {"species": "Выберите собаку, кошку или другое"})

    sql = PET_SELECT + " WHERE 1 = 1"
    params: list = []
    if species:
        sql += " AND p.species = %s"
        params.append(species)
    if query:
        pattern = like_pattern(query)
        sql += (
            " AND (p.name ILIKE %s ESCAPE '!' OR p.description ILIKE %s ESCAPE '!'"
            " OR s.name ILIKE %s ESCAPE '!')"
        )
        params.extend([pattern, pattern, pattern])
    sql += " ORDER BY p.id DESC"

    with connect() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [pet_json(row) for row in rows]


@app.get("/api/pets/{pet_id}")
def get_pet(pet_id: int):
    if not 1 <= pet_id <= 2147483647:
        return fail(404, "Питомец не найден")
    with connect() as conn:
        row = fetch_pet(conn, pet_id)
    if row is None:
        return fail(404, "Питомец не найден")
    return pet_json(row)


@app.post("/api/pets")
async def create_pet(
    name: str = Form(""),
    species: str = Form(""),
    age: str = Form(""),
    description: str = Form(""),
    shelter_id: str = Form(""),
    goal: str = Form("500"),
    photo: UploadFile | None = File(None),
):
    fields = {}
    pet_name = clean(name)
    kind = clean(species)
    pet_age = clean(age)
    about = clean_text(description)
    shelter_raw = clean(shelter_id)
    goal_raw = goal.strip() if isinstance(goal, str) else ""

    if len(pet_name) < 2:
        fields["name"] = "Введите кличку, хотя бы 2 символа"
    elif len(pet_name) > 40:
        fields["name"] = "Кличка длиннее 40 символов"

    if kind not in SPECIES:
        fields["species"] = "Выберите вид"

    if not pet_age:
        fields["age"] = "Укажите возраст"
    elif len(pet_age) > 30:
        fields["age"] = "Возраст длиннее 30 символов"

    if len(about) < 10:
        fields["description"] = "Опишите питомца хотя бы одним предложением"
    elif len(about) > 800:
        fields["description"] = "Описание длиннее 800 символов"

    shelter_num = parse_positive_int(shelter_raw)
    if not shelter_num:
        fields["shelter_id"] = "Выберите приют"

    if goal_raw == "":
        goal_num = 500
    else:
        goal_num = parse_positive_int(goal_raw)
        if goal_num is None or goal_num > 1_000_000:
            fields["goal"] = "Цель — целое число от 0 до 1 000 000"

    photo_bytes = None
    photo_ext = None
    if photo is not None and photo.filename:
        data = await photo.read(MAX_PHOTO + 1)
        extension = image_extension(data)
        if extension is None or len(data) > MAX_PHOTO or len(data) < 32:
            fields["photo"] = "Нужен файл JPEG, PNG или WebP до 5 МБ"
        else:
            photo_bytes = data
            photo_ext = extension

    if fields:
        return fail(422, "Проверьте поля формы", fields)

    saved_path = None
    try:
        with connect() as conn:
            shelter = conn.execute("SELECT id FROM shelters WHERE id = %s", (shelter_num,)).fetchone()
            if shelter is None:
                return fail(422, "Проверьте поля формы", {"shelter_id": "Такого приюта нет"})
            photo_url = f"/media/fallback/{kind}.svg"
            if photo_bytes is not None:
                filename = f"{uuid.uuid4().hex}{photo_ext}"
                saved_path = MEDIA / "uploads" / filename
                saved_path.write_bytes(photo_bytes)
                photo_url = f"/media/uploads/{filename}"
            cursor = conn.execute(
                """
                INSERT INTO pets (name, species, age, description, shelter_id, photo, interests, goal, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, 0, %s, %s) RETURNING id
                """,
                (pet_name, kind, pet_age, about, shelter_num, photo_url, goal_num, now_iso()),
            )
            created = fetch_pet(conn, cursor.fetchone()["id"])
    except Exception:
        if saved_path is not None:
            saved_path.unlink(missing_ok=True)
        raise
    return JSONResponse(status_code=201, content=pet_json(created))


@app.post("/api/pets/{pet_id}/interest")
def mark_interest(pet_id: int):
    if not 1 <= pet_id <= 2147483647:
        return fail(404, "Питомец не найден")
    with connect() as conn:
        row = conn.execute(
            "UPDATE pets SET interests = interests + 1 WHERE id = %s RETURNING id, interests",
            (pet_id,),
        ).fetchone()
    if row is None:
        return fail(404, "Питомец не найден")
    return dict(row)


@app.post("/api/donations")
async def create_donation(request: Request):
    try:
        payload = await request.json()
    except Exception:
        return fail(422, "Проверьте поля формы")
    if not isinstance(payload, dict):
        return fail(422, "Проверьте поля формы")

    fields = {}
    donor = clean(str(payload.get("donor_name") or ""))
    comment = clean_text(str(payload.get("comment") or ""))
    amount = parse_positive_int(payload.get("amount"))
    pet_raw = payload.get("pet_id")

    if donor and len(donor) < 2:
        fields["donor_name"] = "Слишком короткое имя"
    elif len(donor) > 40:
        fields["donor_name"] = "Имя длиннее 40 символов"
    if len(comment) > 280:
        fields["comment"] = "Комментарий длиннее 280 символов"
    if not donor and len(comment) < 2:
        fields["donor_name"] = "Напишите имя или комментарий"
    if amount is None or amount < 1 or amount > 100_000:
        fields["amount"] = "Укажите сумму от 1 до 100 000 BYN"

    pet_id = None
    if isinstance(pet_raw, (bool, float)):
        fields["pet_id"] = "Некорректный питомец"
    elif pet_raw not in (None, "", 0):
        pet_id = parse_positive_int(pet_raw)
        if pet_id is None:
            fields["pet_id"] = "Некорректный питомец"

    if fields:
        return fail(422, "Проверьте поля формы", fields)

    with connect() as conn:
        if pet_id is not None:
            # Два одновременных платежа проверяют остаток по очереди. Сумма
            # вычисляется отдельным запросом после блокировки (READ COMMITTED).
            pet = conn.execute(
                "SELECT goal FROM pets WHERE id = %s FOR UPDATE", (pet_id,)
            ).fetchone()
            if pet is None:
                return fail(422, "Проверьте поля формы", {"pet_id": "Питомец не найден"})
            if pet["goal"] > 0:
                raised = conn.execute(
                    "SELECT COALESCE(SUM(amount), 0) AS raised FROM donations WHERE pet_id = %s",
                    (pet_id,),
                ).fetchone()["raised"]
                remaining = max(0, pet["goal"] - raised)
                if amount > remaining:
                    message = (f"Осталось собрать {remaining} BYN. Уменьшите сумму."
                               if remaining else "Цель достигнута. Можно помочь другому питомцу.")
                    return fail(409, message, {"amount": message})
        cursor = conn.execute(
            """
            INSERT INTO donations (donor_name, comment, amount, pet_id, created_at)
            VALUES (%s, %s, %s, %s, %s) RETURNING id
            """,
            (donor or "Аноним", comment, amount, pet_id, now_iso()),
        )
        donation_id = cursor.fetchone()["id"]
        report = report_payload(conn)
    return JSONResponse(
        status_code=201,
        content={
            "id": donation_id,
            "donor_name": donor or "Аноним",
            "comment": comment,
            "amount": amount,
            "pet_id": pet_id,
            "collected": report["collected"],
            "spent": report["spent"],
            "balance": report["balance"],
        },
    )


@app.get("/api/report")
def report():
    with connect() as conn:
        return report_payload(conn)


@app.get("/")
def index():
    return FileResponse(ROOT / "static" / "index.html")


app.mount("/media", StaticFiles(directory=MEDIA), name="media")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
