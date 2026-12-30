# Demucs + FastAPI + static UI (Railway / local)
FROM python:3.11-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libsndfile1 \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# CPU torch + demucs (numpy must be present before demucs/torch import paths)
RUN pip install --no-cache-dir torch torchaudio --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir "demucs>=4.0.0"

COPY backend ./backend
COPY frontend ./frontend

ENV PYTHONPATH=/app/backend
ENV PORT=8080

EXPOSE 8080

# Single worker; long Demucs jobs need RAM headroom
CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8080} --timeout-keep-alive 300"]