#!/usr/bin/env bash
# Deixa uma EC2 Ubuntu nova pronta pra rodar o Serne.ai.
#
# Uso, dentro da EC2:
#   curl -fsSL https://raw.githubusercontent.com/otaviofranca/serne-ai/main/deploy/setup.sh | bash
# ou, se o repositorio ja estiver clonado:
#   bash /srv/serne/deploy/setup.sh
#
# Pode rodar de novo sem quebrar nada: cada passo confere antes de criar.
set -euo pipefail

REPO="https://github.com/otaviofranca/serne-ai.git"
APP_DIR="/srv/serne"
USUARIO="ubuntu"

passo() { echo; echo "==> $1"; }

passo "Pacotes do sistema"
sudo apt-get update -q
sudo DEBIAN_FRONTEND=noninteractive apt-get install -yq python3-venv python3-pip nginx git

passo "Codigo em $APP_DIR"
sudo mkdir -p "$APP_DIR"
sudo chown "$USUARIO":www-data "$APP_DIR"
if [ -d "$APP_DIR/.git" ]; then
  git -C "$APP_DIR" pull --ff-only
else
  git clone "$REPO" "$APP_DIR"
fi
cd "$APP_DIR"

passo "Ambiente virtual e dependencias"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt

passo "Arquivo .env"
CRIOU_ENV=0
if [ ! -f .env ]; then
  cp .env.example .env
  # IP publico da maquina (Elastic IP), pelo servico de metadados da AWS (IMDSv2)
  TOKEN=$(curl -s -X PUT http://169.254.169.254/latest/api/token -H "X-aws-ec2-metadata-token-ttl-seconds: 60")
  IP=$(curl -s -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/meta-data/public-ipv4)
  SECRET=$(.venv/bin/python -c "import secrets; print(secrets.token_urlsafe(50))")
  sed -i \
    -e "s|^DJANGO_SECRET_KEY=.*|DJANGO_SECRET_KEY=$SECRET|" \
    -e "s|^DJANGO_DEBUG=.*|DJANGO_DEBUG=False|" \
    -e "s|^DJANGO_ALLOWED_HOSTS=.*|DJANGO_ALLOWED_HOSTS=$IP,localhost,127.0.0.1|" \
    -e "s|^DJANGO_LOG_DIR=.*|DJANGO_LOG_DIR=/var/log/serne|" \
    .env
  CRIOU_ENV=1
fi
chmod 640 .env

passo "Pastas de dados e logs"
mkdir -p media private_storage
# fotos de perfil: o Nginx (www-data) precisa ler. O "2" faz as pastas novas
# (media/avatars) herdarem o grupo www-data
sudo chgrp www-data media
chmod 2750 media
chmod 700 private_storage   # PDFs: so o usuario da aplicacao le
sudo mkdir -p /var/log/serne
sudo chown "$USUARIO":www-data /var/log/serne

passo "Banco e arquivos estaticos"
# .env antigo, de antes do DJANGO_LOG_DIR existir
grep -q "^DJANGO_LOG_DIR=" .env || echo "DJANGO_LOG_DIR=/var/log/serne" >> .env
.venv/bin/python manage.py migrate --noinput
.venv/bin/python manage.py collectstatic --noinput -v 0

passo "Gunicorn (systemd)"
sudo cp deploy/serne.service /etc/systemd/system/serne.service
sudo systemctl daemon-reload
sudo systemctl enable serne
sudo systemctl restart serne

passo "Nginx"
if sudo grep -q ssl_certificate /etc/nginx/sites-available/serne 2>/dev/null; then
  echo "HTTPS ja configurado (deploy/https.sh), mantendo a configuracao atual"
else
  sudo cp deploy/nginx.conf /etc/nginx/sites-available/serne
fi
sudo ln -sf /etc/nginx/sites-available/serne /etc/nginx/sites-enabled/serne
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl reload nginx

passo "Pronto"
echo "Servico serne: $(systemctl is-active serne)"
echo "Nginx:         $(systemctl is-active nginx)"
sleep 2
echo "/health:       $(curl -s http://127.0.0.1:8000/health/ || echo sem resposta)"
if [ "$CRIOU_ENV" = 1 ]; then
  echo
  echo "O .env foi criado agora com DEBUG=False, SECRET_KEY nova e o IP da maquina."
  echo "Falta preencher o Gemini: nano $APP_DIR/.env (LLM_PROVIDER=gemini e LLM_API_KEY)"
  echo "Depois: sudo systemctl restart serne"
fi
