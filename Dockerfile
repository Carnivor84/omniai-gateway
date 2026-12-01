FROM node:22-alpine AS frontend
WORKDIR /build
COPY frontend/package.json ./
RUN npm install --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 --create-home gateway
COPY bedrock_runtime.py gateway.py storage.py routing.py accounting.py translation.py advanced_translation.py stream_translation.py distributed.py capabilities.py budget.py provider_adapters.py dashboard.html .
COPY --from=frontend /build/dist /app/frontend/dist
RUN mkdir /data && chown gateway:gateway /data
ENV GATEWAY_DB=/data/gateway.sqlite3
USER gateway
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health',timeout=3)"
CMD ["uvicorn", "gateway:app", "--host", "0.0.0.0", "--port", "8080"]
