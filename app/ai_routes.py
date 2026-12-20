"""Изолированные маршруты для подбора и черновика. В БД ничего не записывают."""
import re

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.db import connect
from app import llm

router = APIRouter(prefix="/api", tags=["AI"])

# Ищем целые слова. Например, «которая» не означает «кот».
_ANIMAL = re.compile(
    r"\b(?:(?P<cat>кошк(?:[ауие]|ой|ами|ам|ах)|кошек|кошечк[ауи]|кис[ау]|"
    r"кот(?:а|у|ы|ов|ик[аи]?|енок|енка|ята|ят)?)|"
    r"(?P<dog>собак(?:[ауие]|ой|ами|ам|ах)?|собачк[ауи]|пес|пса|псов|песик[а]?|"
    r"щенок|щенка|щенки|щенков))\b"
)
_WANT = re.compile(
    r"\b(?:хочу|хотим|хотел[аи]? бы|ищу|ищем|нужен|нужн[аы]|возьму|"
    r"подбери(?:те)?|посоветуй(?:те)?|завести|взять|подойдет)\b"
)
_CONTEXT = re.compile(r"\b(?:у меня|у нас|есть|живет|живут|с|со|без|для|аллергия|боюсь)\b")


def requested_species(profile: str) -> str | None:
    """Ограничиваем выбор при явном запросе одного вида. Остальное оценивает модель."""
    text = profile.casefold().replace("ё", "е")
    explicit, short = set(), set()
    for clause in re.split(r"[,;.!?\n]|\b(?:но|а)\b", text):
        for animal in _ANIMAL.finditer(clause):
            before = clause[:animal.start()]
            if re.search(r"\bне\b", before) or re.match(r"\s+не\s+(?:хочу|нуж|подойд)", clause[animal.end():]):
                continue
            wants = list(_WANT.finditer(before))
            context = before[wants[-1].end():] if wants else before
            if _CONTEXT.search(context):
                continue
            (explicit if wants else short).add(animal.lastgroup)
    kinds = explicit or short
    return next(iter(kinds)) if len(kinds) == 1 else None


class MatchRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    profile: str = Field(min_length=10, max_length=1000)


class DraftRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    notes: str = Field(min_length=10, max_length=1400)


def ai_error(exc):
    if isinstance(exc, llm.ModelUnavailable):
        return JSONResponse({"error": "Модель недоступна. Можно продолжить вручную."}, status_code=503)
    return JSONResponse({"error": "Не удалось проверить ответ модели. Попробуйте уточнить описание."}, status_code=502)


@router.post("/match")
def match(body: MatchRequest):
    # Фильтруем до LIMIT. Проверка ID в llm.recommend теперь учитывает вид.
    species = requested_species(body.profile)
    query = "SELECT id, name, species, age, description FROM pets"
    params = ()
    if species:
        query += " WHERE species = %s"
        params = (species,)
    query += " ORDER BY id DESC LIMIT 50"
    with connect() as conn:
        pets = [dict(row) for row in conn.execute(query, params)]
    try:
        return {"matches": llm.recommend(body.profile, pets)}
    except (llm.ModelUnavailable, llm.WrongAnswer) as exc:
        return ai_error(exc)


@router.post("/ai/pet-draft")
def pet_draft(body: DraftRequest):
    try:
        return {"draft": llm.extract_draft(body.notes)}
    except (llm.ModelUnavailable, llm.WrongAnswer) as exc:
        return ai_error(exc)


@router.get("/ai/status")
def ai_status():
    return llm.model_status()
