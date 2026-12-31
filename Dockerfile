FROM node:22.14.0-alpine@sha256:9bef0ef1e268f60627da9ba7d7605e8831d5b56ad07487d24d1aa386336d1944 AS ui
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY src src
COPY tsconfig.json index.html vite.config.js ./
RUN npm run build

FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && mkdir /data && chown 1000 /data
COPY *.py ./
COPY policies policies
COPY --from=ui /app/dist dist
ENV PORT=7860 DB_PATH=/data/ops.db PYTHONDONTWRITEBYTECODE=1
USER 1000
EXPOSE 7860
CMD ["sh","-c","exec uvicorn main:app --host 0.0.0.0 --port ${PORT} --workers 1"]
ENV VECTOR_CACHE=/data/vectors
