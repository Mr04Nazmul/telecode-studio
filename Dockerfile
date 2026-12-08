FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends gcc g++ nodejs git curl && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY frontend/dist ./frontend/dist
ENV DATA_DIR=/tmp/telecode-data EXECUTOR_MODE=auto JUDGE0_URL=https://ce.judge0.com MAX_EXEC_SECONDS=10 MAX_MEMORY_MB=2048 DEV_AUTH=false FRONTEND_DIST=/app/frontend/dist
EXPOSE 7860
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
