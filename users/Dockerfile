FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 --create-home app
COPY common.py observability.py ./
COPY users ./users
COPY ops/postgres/cloud-root.crt /app/cloud-root.crt
USER app
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn users.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log"]
