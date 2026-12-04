#!/usr/bin/env bash
# Instala The Warp Zone en un servidor Ubuntu 22.04/24.04 (probado en la lógica; ejecútalo como root).
# Uso:  sudo bash deploy/instalar.sh  tu-dominio.com      (o sin argumento para usar solo la IP, sin HTTPS)
set -euo pipefail
DOMINIO="${1:-}"
APP=/opt/tienda_tcg
DATOS=/var/lib/tienda

apt-get update || true
apt-get install -y python3-venv python3-pip debian-keyring debian-archive-keyring apt-transport-https curl gpg ufw
# Caddy: servidor web que consigue el certificado HTTPS solo
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor --yes -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' > /etc/apt/sources.list.d/caddy-stable.list
apt-get update || true; apt-get install -y caddy

mkdir -p "$APP" "$DATOS/media"
cp -r "$(dirname "$0")/../." "$APP/"
cd "$APP"
python3 -m venv venv
./venv/bin/pip install -q fastapi "uvicorn[standard]" sqlalchemy pyjwt python-multipart email-validator httpx

# Clave secreta propia (no la cambies después o se cerrarán todas las sesiones)
if [ ! -f /etc/tienda.env ]; then
  cat > /etc/tienda.env <<ENV
TIENDA_SECRET=$(openssl rand -hex 32)
TIENDA_DB=sqlite:////var/lib/tienda/tienda.db
TIENDA_MEDIA=/var/lib/tienda/media
TIENDA_CORS=*
ENV
  chmod 600 /etc/tienda.env
fi

cp deploy/tienda.service /etc/systemd/system/tienda.service
if [ -n "$DOMINIO" ]; then
  sed "s/TU_DOMINIO/$DOMINIO/" deploy/Caddyfile.dominio > /etc/caddy/Caddyfile
else
  cp deploy/Caddyfile.ip /etc/caddy/Caddyfile
fi
systemctl daemon-reload
systemctl enable --now tienda
systemctl restart caddy

ufw allow OpenSSH && ufw allow 80 && ufw allow 443 && ufw --force enable
echo
echo "Listo. Ahora crea al dueño:   cd $APP && set -a && . /etc/tienda.env && set +a && ./venv/bin/python crear_usuario.py"
