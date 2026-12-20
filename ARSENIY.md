# Арсению · как забрать изменения

Если у вас нет более свежих правок, открой папку daylapu в VS Code и следуй README.md. В этой папке все изменения уже применены. Патч для неё не нужен.

Если Арсений продолжал разработку, сохрани свою версию в отдельной ветке или копии. Изменения в changes.patch рассчитаны на файлы из чата, разложенные как в исходном README. Проверь из корня своего репозитория, указав фактический путь к патчу:

~~~powershell
git apply --check --ignore-space-change ..\changes.patch
~~~

Только если проверка проходит, выполни:

~~~powershell
git apply --ignore-space-change ..\changes.patch
~~~

Патч включает изменённые и новые текстовые файлы, кроме README. Добавь оригинальные фотографии .webp в app/media/pets, заглушки dog.svg, cat.svg, other.svg в app/media/fallback и favicon.svg в app/static из папки daylapu. Сверь README.md вручную. Не копируй поверх своих файлов .env, базу и app/media/uploads.

## Если git apply не подходит

Открой changes.patch как текст. Знак + отмечает новые строки, знак − отмечает старые. Удобнее взять новые файлы из daylapu и сравнить остальные через VS Code → Select for Compare → Compare with Selected.

1. Скопируй app/llm.py, app/ai_routes.py, app/demo_sqlite.py, app/static/ai.js, app/static/ai.css, sql/01_pawworld.sql, setup_db.py, check_postgres.py и tests/. Перенеси настройки из .env.example и новые зависимости из requirements.txt. Исключи .env в .gitignore.
2. Для PostgreSQL возьми app/db.py полностью. Сверь app/main.py с вашей версией. Обязательно перенеси импорты, include_router, health, плейсхолдеры %s, ILIKE и RETURNING. Ветки с cursor.lastrowid несовместимы с PostgreSQL. Если вам нужно только AI на текущей SQLite, достаточно app/llm.py, app/ai_routes.py и двух строк из пункта 3. Для этого отдельного варианта LLM_MODEL, LLM_BASE_URL и LLM_API_KEY должны поступать из окружения или загружаться через python-dotenv.
3. Для регистрации двух AI-маршрутов в main.py добавь импорт в начало файла и вызов сразу после создания app. В новой сборке эти строки уже есть.

~~~python
from app.ai_routes import router as ai_router
~~~

~~~python
app.include_router(ai_router)
~~~

4. В index.html подключи ai.css в head, ai.js перед app.js.

~~~html
<link rel="stylesheet" href="/static/ai.css">
<script src="/static/ai.js"></script>
~~~

5. В app.js в массиве дочерних элементов функции renderCatalog() перед toolbar добавь строку:

~~~js
typeof aiPanel === "function" ? aiPanel("match") : null,
~~~

6. В конце renderAdd() замени одну строку appNode.replaceChildren с [form] на две:

~~~js
const draft = typeof aiPanel === "function" ? aiPanel("draft", form) : null;
appNode.replaceChildren(el("section", {}, [draft, form]));
~~~

7. Проверь команды запуска из README.md. Перед показом открой /api/health и /docs, проверь новую анкету с фото и перевод 25 BYN. Закрытый доступ к модели или неуказанное имя модели не блокируют основной сценарий.
