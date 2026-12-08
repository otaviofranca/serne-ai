#!/usr/bin/env bash
# Atualiza o servidor com o que esta na main.
#
# Uso, dentro da EC2:
#   bash /srv/serne/deploy/update.sh
#
# Para no primeiro erro (set -e). No fim mostra se o servico subiu.
set -euo pipefail

cd /srv/serne

echo "==> git pull"
git pull --ff-only

echo "==> dependencias"
.venv/bin/pip install -q -r requirements.txt

echo "==> migrate"
.venv/bin/python manage.py migrate --noinput

echo "==> collectstatic"
.venv/bin/python manage.py collectstatic --noinput -v 0

echo "==> reiniciando"
sudo systemctl restart serne
sleep 2

status=$(systemctl is-active serne || true)
echo "Servico serne: $status"
if [ "$status" != "active" ]; then
  echo "O servico nao subiu. Veja o erro com: sudo journalctl -u serne -n 50"
  exit 1
fi
echo "/health:       $(curl -s http://127.0.0.1:8000/health/ || echo sem resposta)"
