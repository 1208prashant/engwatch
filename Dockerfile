FROM node:22-alpine AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend .
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --system --uid 10001 engwatch && mkdir /data && chown engwatch /data
COPY engwatch ./engwatch
COPY config ./config
COPY --from=ui /ui/dist ./frontend/dist
USER engwatch
ENV DATABASE_URL=sqlite:////data/engwatch-demo.db
EXPOSE 8000
CMD ["python","-m","uvicorn","engwatch.main:app","--host","0.0.0.0","--port","8000","--no-access-log"]
