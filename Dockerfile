# Immagine minimale: Python standard + SQLite, nessuna dipendenza esterna (~60 MB)
FROM python:3.13-alpine

RUN apk add --no-cache tzdata \
 && adduser -D -u 1000 app \
 && mkdir /data && chown app:app /data

WORKDIR /app
COPY app/ /app/

USER app
ENV DATA_DIR=/data PORT=8080 TZ=Europe/Rome PYTHONUNBUFFERED=1
EXPOSE 8080
VOLUME ["/data"]

HEALTHCHECK --interval=60s --timeout=5s --start-period=10s \
  CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8080/healthz',timeout=4)"

CMD ["python", "server.py"]
