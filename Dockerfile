FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN groupadd --system app && useradd --system --gid app --home-dir /app app

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

COPY . .
RUN mkdir -p /app/data && chown -R app:app /app


FROM base AS test

RUN pip install --no-cache-dir -r requirements-dev.txt
USER app
CMD ["python", "-m", "pytest", "-q"]


FROM base AS runtime

USER app
EXPOSE 8000
CMD ["python", "app.py"]
