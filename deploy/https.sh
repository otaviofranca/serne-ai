#!/usr/bin/env bash
# Liga o HTTPS com certificado gratuito do Let's Encrypt (Certbot).
#
# Uso, dentro da EC2, depois do setup.sh:
#   bash /srv/serne/deploy/https.sh serne-3-128-74-84.sslip.io
#
# O domínio precisa apontar pro Elastic IP. O sslip.io faz isso sem cadastro:
# serne-3-128-74-84.sslip.io responde com o IP 3.128.74.84.
# Pode rodar de novo: o Certbot só pede certificado novo se precisar.
set -euo pipefail

DOMINIO="${1:?Informe o dominio. Ex.: bash deploy/https.sh serne-3-128-74-84.sslip.io}"
APP_DIR="/srv/serne"
cd "$APP_DIR"

passo() { echo; echo "==> $1"; }

passo "Certbot"
sudo apt-get install -yq certbot

passo "Liberando o desafio do Let's Encrypt na porta 80"
sudo mkdir -p /var/www/html/.well-known/acme-challenge
if ! sudo grep -q ssl_certificate /etc/nginx/sites-available/serne; then
  # ainda no nginx.conf (so HTTP): o desafio passa pela location do acme-challenge
  sudo cp deploy/nginx.conf /etc/nginx/sites-available/serne
  sudo nginx -t && sudo systemctl reload nginx
fi

passo "Certificado para $DOMINIO"
sudo certbot certonly --webroot -w /var/www/html -d "$DOMINIO" \
  --agree-tos --register-unsafely-without-email --non-interactive --keep-until-expiring \
  --deploy-hook "systemctl reload nginx"

passo "Nginx com HTTPS"
sed "s/DOMINIO/$DOMINIO/g" deploy/nginx-https.conf | sudo tee /etc/nginx/sites-available/serne > /dev/null
sudo nginx -t
sudo systemctl reload nginx

passo "Arquivo .env"
# dominio no ALLOWED_HOSTS (sem repetir se ja estiver la)
if ! grep -q "^DJANGO_ALLOWED_HOSTS=.*$DOMINIO" .env; then
  sed -i "s|^DJANGO_ALLOWED_HOSTS=|DJANGO_ALLOWED_HOSTS=$DOMINIO,|" .env
fi
for linha in "DJANGO_CSRF_TRUSTED_ORIGINS=https://$DOMINIO" "DJANGO_HTTPS=True"; do
  chave="${linha%%=*}"
  if grep -q "^$chave=" .env; then
    sed -i "s|^$chave=.*|$linha|" .env
  else
    echo "$linha" >> .env
  fi
done
sudo systemctl restart serne
sleep 2

passo "Pronto"
echo "Servico serne: $(systemctl is-active serne)"
echo "https://$DOMINIO/health/ -> $(curl -s https://$DOMINIO/health/ || echo sem resposta)"
echo "Renovacao automatica: $(systemctl is-active certbot.timer)"
