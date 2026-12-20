FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /srv/daylapu
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt \
 && groupadd --gid 10001 web \
 && useradd --uid 10001 --gid 10001 --no-create-home web
COPY app/ app/
COPY sql/ sql/
COPY tests/ tests/
COPY setup_db.py check_postgres.py ./
RUN mkdir -p app/media/uploads && chown 10001:10001 app/media/uploads
USER 10001:10001
EXPOSE 8000
CMD ["sh","-ec","python setup_db.py --auto && exec python -m uvicorn app.main:app --host 0.0.0.0 --port 8000"]
