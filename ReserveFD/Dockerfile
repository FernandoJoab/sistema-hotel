# Para servicios de contenedores (Azure Container Apps / App Service, Fly.io, Railway, Render...).
# IMPORTANTE: monta un volumen persistente en /data; sin él, SQLite pierde los datos al reiniciar.
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 RESERVEFD_PRODUCCION=1 RESERVEFD_DB=/data/reservefd.db \
    RESERVEFD_HOST=0.0.0.0 RESERVEFD_PORT=5000 RESERVEFD_TZ=America/Mexico_City RESERVEFD_PROXY=*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN mkdir -p /data
VOLUME /data
EXPOSE 5000
# Variables obligatorias al crear el servicio: RESERVEFD_SECRET, RESERVEFD_ADMIN_CORREO, RESERVEFD_ADMIN_PASSWORD
CMD ["python", "servidor.py"]
