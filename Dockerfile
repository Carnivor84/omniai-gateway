FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 --create-home gateway
COPY gateway.py storage.py routing.py accounting.py translation.py dashboard.html .
RUN mkdir /data && chown gateway:gateway /data
ENV GATEWAY_DB=/data/gateway.sqlite3
USER gateway
EXPOSE 8080
CMD ["uvicorn", "gateway:app", "--host", "0.0.0.0", "--port", "8080"]
