# Serne.ai

Trabalho final de TPCA. É uma aplicação web onde o usuário envia PDFs e gera resumos com IA (Google Gemini), tanto de um arquivo só quanto de vários arquivos juntos (resumo integrado). A aplicação roda numa EC2 da AWS dentro de uma VPC criada para o projeto.

As tarefas e quem está fazendo cada uma ficam no [board do projeto](https://github.com/users/otaviofranca/projects/8).

A arquitetura, com os diagramas da AWS, do banco e dos fluxos de upload e resumo, está em [`docs/arquitetura.md`](docs/arquitetura.md).

## Funcionalidades

- Cadastro e login (nome completo, username, e-mail e senha; foto e descrição são opcionais)
- Edição de perfil e troca de senha
- Upload de PDF de até 50 MB (o sistema confere se é PDF mesmo, não só a extensão)
- Lista dos PDFs do usuário, com seleção de um ou vários
- Resumo de um PDF
- Resumo integrado de vários PDFs
- Dashboard com os documentos e resumos mais recentes
- Cada usuário só vê os próprios arquivos

## Tecnologias

- Python 3.12 e Django 5.1
- Templates do Django com Bootstrap 5
- SQLite como banco (no PC e na EC2). O código já aceita PostgreSQL pelo `DATABASE_URL`, se um dia precisar
- PyMuPDF para tirar o texto dos PDFs
- Google Gemini para gerar os resumos
- Nginx e Gunicorn na EC2 (Ubuntu)

## Organização das pastas

```
config/       configurações do Django
accounts/     usuário, cadastro, login e perfil
core/         dashboard
documents/    upload e listagem dos PDFs
summaries/    resumos e integração com o Gemini (llm_service.py)
deploy/       arquivos de configuração do Nginx, Gunicorn e systemd
templates/    páginas HTML
static/       CSS e JS
```

Os PDFs enviados ficam na pasta `private_storage/`, que não tem acesso público. As fotos de perfil ficam em `media/`. As duas pastas são criadas sozinhas e não vão para o Git.

## Como rodar localmente

Precisa ter Python 3.12 (ou mais novo) e Git.

```bash
git clone https://github.com/otaviofranca/serne-ai.git
cd serne-ai

python -m venv .venv
# no Windows (PowerShell):
.venv\Scripts\Activate.ps1
# no Linux/Mac:
source .venv/bin/activate

pip install -r requirements.txt

cp .env.example .env    # no Windows: copy .env.example .env

python manage.py migrate
python manage.py createsuperuser   # opcional, só pra entrar no /admin
python manage.py runserver
```

Depois é só abrir http://127.0.0.1:8000.

Com `LLM_PROVIDER=mock` no `.env` o sistema funciona sem chave de API. Ele devolve um texto fixo no lugar do resumo, o que serve para testar as telas. Para usar o Gemini de verdade, coloque `LLM_PROVIDER=gemini`, a chave em `LLM_API_KEY` e o modelo em `LLM_MODEL`. O `.env` nunca deve ir para o Git.

Para rodar os testes:

```bash
python manage.py test
```

## Deploy na AWS

Tudo fica na região **us-east-2 (Ohio)**. A conta usa o plano gratuito da AWS, que só libera essa região. Os recursos têm a tag `Projeto=serne`, o que facilita achar (e apagar) tudo depois.

Endereço da aplicação: **https://serne-3-128-74-84.sslip.io** (o http e o IP direto redirecionam pra ele)

Prints do console de cada recurso em [`docs/prints/aws/`](docs/prints/aws/).

### 1. VPC

| Recurso | Nome | Configuração |
|---|---|---|
| VPC | `serne-vpc` | CIDR `10.0.0.0/16`, com nomes DNS ligados |
| Subnet pública | `serne-subnet-publica` | `10.0.1.0/24` em `us-east-2a`, com IP público automático, onde fica a EC2 |
| Subnet privada | `serne-subnet-privada` | `10.0.2.0/24` em `us-east-2b`, sem saída para a internet, reservada para um banco separado (RDS) no futuro |
| Internet Gateway | `serne-igw` | ligado à `serne-vpc` |
| Tabela de rotas pública | `serne-rt-publica` | `10.0.0.0/16` local e `0.0.0.0/0` para o `serne-igw`, associada à subnet pública |
| Tabela de rotas privada | `serne-rt-privada` | só a rota local `10.0.0.0/16`, associada à subnet privada |

### 2. Security Groups

A AWS não aceita nome de Security Group começando com `sg-`, por isso os nomes são `serne-app` e `serne-db`.

`serne-app` (EC2):

| Tipo | Porta | Origem/Destino | Para quê |
|---|---|---|---|
| Entrada | 80 | 0.0.0.0/0 | HTTP |
| Entrada | 443 | 0.0.0.0/0 | HTTPS |
| Entrada | 22 | IP de quem administra (/32) | SSH |
| Saída | 443 | 0.0.0.0/0 | API do Gemini e instalação de pacotes |
| Saída | 80 | 0.0.0.0/0 | apt |
| Saída | 5432 | `serne-db` | banco (só se usar RDS) |

A regra padrão de saída (tudo liberado) foi removida, então a EC2 só consegue sair pelas portas da tabela. Testado no servidor: a 443 (Gemini) e a 80 (apt) respondem e outras portas, como a 8080, ficam bloqueadas. O DNS e o horário da AWS (`169.254.169.253` e `169.254.169.123`) não passam pelo Security Group, por isso não precisam de regra.

`serne-db` (RDS, opcional): entrada na 5432 só a partir do `serne-app` e nenhuma regra de saída.

### 3. EC2

| Item | Valor |
|---|---|
| Nome | `serne-ec2` |
| Imagem | Ubuntu 24.04 LTS (amd64) |
| Tipo | `t3.small`: 2 vCPUs e 2 GB de RAM |
| Disco | 20 GB gp3 |
| Rede | `serne-subnet-publica`, Security Group `serne-app` |
| Elastic IP | `serne-eip`, **3.128.74.84** (o endereço não muda se a máquina reiniciar) |
| Chave SSH | `serne-key` (ed25519), guardada fora do repositório |

Por que a `t3.small`: com 1 GB (`t3.micro`) os 3 workers do Gunicorn abrindo PDFs de até 50 MB ficam no limite da memória. A `t3.small` tem o dobro de RAM e também entra no plano gratuito. O acesso aos metadados da instância exige token (IMDSv2).

### 4. Instalar a aplicação na EC2

O `deploy/setup.sh` faz tudo: instala os pacotes (Python, Nginx, Git), clona o repositório em `/srv/serne`, cria o venv, gera o `.env` com `DEBUG=False`, uma `SECRET_KEY` nova e o IP da máquina, roda `migrate` e `collectstatic` e liga o Gunicorn e o Nginx. Pode rodar de novo sem quebrar nada.

```bash
ssh -i serne-key.pem ubuntu@3.128.74.84
curl -fsSL https://raw.githubusercontent.com/otaviofranca/serne-ai/main/deploy/setup.sh | bash
```

No fim ele avisa para preencher o Gemini no `.env` (`LLM_PROVIDER=gemini`, `LLM_API_KEY` e `LLM_MODEL`). Depois:

```bash
sudo systemctl restart serne
```

### 5. Atualizar depois de mudanças na `main`

```bash
bash /srv/serne/deploy/update.sh
```

Ele faz `git pull`, instala as dependências, roda `migrate` e `collectstatic`, reinicia o serviço e para no primeiro erro. No fim mostra se o serviço subiu e a resposta do `/health`.

### 6. Conferir se está tudo de pé

| O quê | Como |
|---|---|
| Site respondendo e banco ok | `curl https://serne-3-128-74-84.sslip.io/health/` deve responder `ok` |
| Serviço da aplicação | `systemctl status serne` |
| Logs da aplicação | `tail -f /var/log/serne/serne.log` (gira em 5 MB) ou `sudo journalctl -u serne -f` |
| Logs do Nginx | `sudo tail -f /var/log/nginx/error.log` |
| Avisos de segurança do Django | `cd /srv/serne && .venv/bin/python manage.py check --deploy` |

Os PDFs ficam em `/srv/serne/private_storage` (permissão `700`), fora de qualquer URL do Nginx: `/private_storage/` dá 404 e `/media/` não lista arquivos (403). O download só sai pela view que confere o dono.

Com o HTTPS ligado (`DJANGO_HTTPS=True`), o `check --deploy` não mostra nenhum aviso. Dois foram silenciados de propósito no `settings.py`: o do `X_FRAME_OPTIONS`, porque o visualizador de PDF usa `<iframe>` do próprio site, e o do HSTS preload, que é para domínios fixos na lista dos navegadores.

### 7. HTTPS

O domínio é o `serne-3-128-74-84.sslip.io`. O [sslip.io](https://sslip.io) é um DNS gratuito que devolve o IP escrito no próprio nome (o `serne-` da frente é só o nome do sistema), então não precisa de cadastro nem de configurar DNS. O certificado é do Let's Encrypt, pedido pelo Certbot.

```bash
bash /srv/serne/deploy/https.sh serne-3-128-74-84.sslip.io
```

O script:

1. instala o Certbot e pede o certificado pelo desafio HTTP (porta 80, já aberta no `serne-app`)
2. troca a configuração do Nginx pelo `deploy/nginx-https.conf`: a porta 80 só redireciona pra HTTPS, e o acesso pelo IP vai pro domínio
3. coloca o domínio no `DJANGO_ALLOWED_HOSTS` e no `DJANGO_CSRF_TRUSTED_ORIGINS` e liga o `DJANGO_HTTPS=True` no `.env`, o que ativa cookies seguros, redirecionamento pra https e HSTS no Django

O certificado vale 90 dias e o `certbot.timer` renova sozinho. Rodar o `setup.sh` de novo não desfaz o HTTPS.

## Como contribuir

Cada tarefa do board tem um ID (ex.: `IA-01`). O fluxo é:

```bash
git checkout main
git pull
git checkout -b feature/IA-01-gemini
# fazer a tarefa
python manage.py test
git add .
git commit -m "IA-01: integração com o Gemini"
git push -u origin feature/IA-01-gemini
# abrir o PR no GitHub e pedir revisão de outra pessoa do grupo
```

- Nada vai direto pra `main`, tudo passa por PR revisado por outra pessoa.
- Antes de abrir o PR, rodar os testes. Eles usam o mock, então não gastam a cota do Gemini.
- Chave de API só no `.env`. Se vazar no GitHub, apagar a chave no AI Studio e criar outra.
- Ao abrir o PR, mover o cartão pra coluna certa no board e colocar `Closes #N` na descrição pra fechar a issue junto.

## Equipe

| Nome | Parte |
|---|---|
| Otávio ([@otaviofranca](https://github.com/otaviofranca)) | Identidade visual, layout base, landing page, login/cadastro e páginas de erro |
| João ([@JoaoMBarros](https://github.com/JoaoMBarros)) | Integração com o Gemini e telas de documentos e resumos |
| Cielio ([@Cieliocas](https://github.com/Cieliocas)) | AWS, deploy, dashboard e perfil |
