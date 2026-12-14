# Production container for Smart PCB AOI API + Dashboard (Render / Railway / HF Spaces / Fly.io)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    AOI_DATA_DIR=/tmp/aoi_data

WORKDIR /app

# OpenCV headless minimal runtime libs
RUN apt-get update && apt-get install -y --no-install-recommends \
    libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY aoi ./aoi
COPY api ./api
COPY settings ./settings
COPY validation ./validation
COPY data/case44000012 ./data/case44000012
COPY data/ablation ./data/ablation
COPY aoi-dashboard/out ./aoi-dashboard/out

EXPOSE 8000
CMD ["sh", "-c", "uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
