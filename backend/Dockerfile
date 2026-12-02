# Image backend SaleAI (không kèm giọng nói/OCR; cài thêm [voice]/[paddle] khi cần).
# Build từ thư mục gốc repo để có data/catalog:
#   docker build -f backend/Dockerfile -t saleai-backend .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DB_PATH=/data/saleai.sqlite3 \
    FORWARDED_ALLOW_IPS=127.0.0.1

WORKDIR /app
# Giữ cấu trúc /app/backend + /app/data để REPO_ROOT trong saleai/config.py trỏ đúng /app.
COPY backend /app/backend
COPY data /app/data
# Cài editable để gói giữ cạnh data/ và saleai/static; uvicorn nằm trong extras dev nên cài riêng.
RUN pip install -e ./backend "uvicorn>=0.30" "websockets>=12" \
 && useradd --system --uid 10001 saleai \
 && mkdir -p /data && chown saleai /data

USER saleai
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
  CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/health', timeout=2)"

# --no-access-log: anon_id nằm trong query của GET/DELETE /shop/profile, không để vào log truy cập.
# --proxy-headers chỉ tin X-Forwarded-For từ IP trong FORWARDED_ALLOW_IPS (IP/dải của proxy, không dùng *).
CMD ["sh", "-c", "exec uvicorn saleai.main:app --host 0.0.0.0 --port 8000 --no-access-log --proxy-headers --forwarded-allow-ips \"$FORWARDED_ALLOW_IPS\" --ws-max-size 10485760 --ws-max-queue 4 --ws-per-message-deflate false"]
