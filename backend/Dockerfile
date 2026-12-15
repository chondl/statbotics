# Cloud Run image for the statbotics backend (single service, all routes).
# This is what the mirror runs. The leftover App Engine YAML in deploy/ belongs
# to the upstream split-service layout and is unused on this branch.
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# DB retirement Phase 4: there is no relational database, so there is no
# psycopg2 pin to rewrite here any more (the build used to swap the source
# psycopg2 pin for psycopg2-binary to avoid needing a libpq/compile toolchain).
COPY requirements.txt ./
RUN pip install -r requirements.txt

COPY . .

# Cloud Run injects $PORT (default 8080). Single gunicorn/uvicorn worker mirrors
# prod's data service (structurally single-writer); -t 1200 covers long ETL runs.
# The settings check (standard library) runs first: a revision missing a setting
# exits 1 naming it before gunicorn starts, so it never listens (F5.2).
# tests/test_startup.py runs this line. The worker class (src/serving.py) is
# uvicorn's, stamping when each request was read for the API latency lines.
ENV PORT=8080
CMD python3 -m src.settings --check server && \
    exec gunicorn -w 1 -t 1200 -k src.serving.Worker \
    --bind :$PORT main:app
