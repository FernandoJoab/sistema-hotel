#!/usr/bin/env bash
# Instala ReserveFD en un servidor Ubuntu 22.04 o 24.04 (VPS en la nube) con HTTPS automático.
# Uso (como root):  sudo bash deploy/instalar_en_servidor.sh DOMINIO CORREO_ADMIN 'CONTRASEÑA_ADMIN' ["Nombre del hotel"]
#   DOMINIO  = reservas.mihotel.com (debe apuntar a la IP del servidor).  Para una prueba sin dominio usa ":80" (sin HTTPS).
set -euo pipefail
DOM="${1:?Falta el dominio. Ejemplo: reservas.mihotel.com}"
ADMIN="${2:?Falta el correo del administrador}"
PASS="${3:?Falta la contraseña del administrador}"
HOTEL="${4:-Mi Hotel}"
[ "$(id -u)" -eq 0 ] || { echo "Ejecuta con sudo."; exit 1; }
[ "${#PASS}" -ge 10 ] || { echo "La contraseña del administrador debe tener al menos 10 caracteres."; exit 1; }
APP=/opt/reservefd; DATOS=/var/lib/reservefd; ENVF=/etc/reservefd.env
SRC="$(cd "$(dirname "$0")/.." && pwd)"

echo ">> Instalando paquetes..."
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y python3 python3-venv python3-pip ufw rsync curl gpg debian-keyring debian-archive-keyring apt-transport-https
if ! command -v caddy >/dev/null; then
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor --yes -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update -y && apt-get install -y caddy
fi

echo ">> Zona horaria de México (los turnos usan la hora local)..."
timedatectl set-timezone America/Mexico_City || true

echo ">> Copiando la aplicación..."
id reservefd >/dev/null 2>&1 || useradd --system --home "$APP" --shell /usr/sbin/nologin reservefd
mkdir -p "$APP" "$DATOS"
rsync -a --delete --exclude '.venv' --exclude '*.db' --exclude 'respaldos' --exclude 'secret.key' --exclude '*.log' --exclude '__pycache__' --exclude 'deploy' --exclude '*.bat' --exclude '*.ps1' "$SRC/" "$APP/"
python3 -m venv "$APP/.venv"
"$APP/.venv/bin/pip" install -q --upgrade pip
"$APP/.venv/bin/pip" install -q -r "$APP/requirements.txt"
chown -R reservefd:reservefd "$APP" "$DATOS"

echo ">> Configuración (clave secreta, administrador)..."
if [ ! -f "$ENVF" ]; then
  umask 077
  cat > "$ENVF" <<ENV
RESERVEFD_PRODUCCION=1
RESERVEFD_HOST=127.0.0.1
RESERVEFD_PORT=5000
RESERVEFD_DB=$DATOS/reservefd.db
RESERVEFD_SECRET=$(openssl rand -hex 32)
RESERVEFD_TZ=America/Mexico_City
RESERVEFD_HOTEL=$HOTEL
RESERVEFD_ADMIN_CORREO=$ADMIN
RESERVEFD_ADMIN_PASSWORD=$PASS
ENV
fi
chmod 600 "$ENVF"

echo ">> Servicio que arranca solo y se reinicia si falla..."
cat > /etc/systemd/system/reservefd.service <<UNIT
[Unit]
Description=ReserveFD
After=network.target

[Service]
User=reservefd
WorkingDirectory=$APP
EnvironmentFile=$ENVF
ExecStart=$APP/.venv/bin/python servidor.py
Restart=always
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full
ReadWritePaths=$DATOS $APP

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now reservefd

echo ">> HTTPS con Caddy..."
cat > /etc/caddy/Caddyfile <<CADDY
$DOM {
    encode gzip
    reverse_proxy 127.0.0.1:5000
}
CADDY
systemctl enable caddy && systemctl reload caddy || systemctl restart caddy

echo ">> Firewall (solo SSH, HTTP y HTTPS)..."
ufw allow OpenSSH >/dev/null; ufw allow 80/tcp >/dev/null; ufw allow 443/tcp >/dev/null
ufw --force enable >/dev/null

sleep 4
systemctl is-active --quiet reservefd && echo "ReserveFD está activo." || { echo "El servicio no arrancó. Revisa: journalctl -u reservefd -n 50"; exit 1; }
echo
echo "Listo. Abre https://$DOM e inicia sesión con $ADMIN"
echo "Recomendado: borra la línea RESERVEFD_ADMIN_PASSWORD de $ENVF (ya no se usa) y reinicia con: systemctl restart reservefd"
echo "Datos y respaldos diarios en: $DATOS   |   Ver errores: journalctl -u reservefd -f"
