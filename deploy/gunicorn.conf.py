# Configuração do Gunicorn (servidor da aplicação em produção)
bind = "127.0.0.1:8000"  # só o Nginx acessa; a porta 8000 NÃO fica aberta no Security Group
workers = 3              # regra comum: 2 x núcleos + 1
timeout = 120            # o padrão é 30s, pouco pra gerar resumo
accesslog = "-"
errorlog = "-"
