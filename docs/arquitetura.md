# Arquitetura do Serne.ai

Este documento mostra como as partes do Serne.ai se encaixam: a infraestrutura na AWS, o caminho de uma requisição até o Django, o código, o banco e os dois fluxos principais (upload e resumo). Os valores de cada recurso da AWS estão no [README](../README.md#deploy-na-aws) e os tempos medidos estão em [`tempos.md`](tempos.md).

## 1. Visão geral

```mermaid
flowchart LR
    U["Usuário<br>(navegador)"] -->|HTTPS 443| N
    subgraph EC2["EC2 serne-ec2 (t3.small, Ubuntu 24.04)"]
        N["Nginx<br>HTTPS, arquivos estáticos"] -->|127.0.0.1:8000| G["Gunicorn<br>3 workers"]
        G --> D["Django<br>accounts, core, documents, summaries"]
        D --> DB[("SQLite")]
        D --> PS["private_storage/<br>PDFs"]
        D --> M["media/<br>fotos de perfil"]
    end
    D -->|HTTPS 443| GEM["Google Gemini<br>gemini-3.5-flash-lite"]
```

O usuário só fala com o Nginx. O Nginx cuida do HTTPS, entrega CSS, JS e fotos de perfil direto do disco e repassa o resto para o Gunicorn, que roda o Django. O Django guarda os dados no SQLite, os PDFs numa pasta sem acesso público e chama o Gemini para gerar os resumos.

## 2. Infraestrutura na AWS

```mermaid
flowchart TB
    INT(("Internet"))
    subgraph VPC["serne-vpc 10.0.0.0/16 (us-east-2)"]
        IGW["Internet Gateway<br>serne-igw"]
        subgraph PUB["serne-subnet-publica 10.0.1.0/24 (us-east-2a)"]
            EC2["serne-ec2<br>Security Group serne-app<br>Elastic IP 3.128.74.84"]
        end
        subgraph PRIV["serne-subnet-privada 10.0.2.0/24 (us-east-2b)"]
            RDS["reservada para um RDS<br>Security Group serne-db"]
        end
    end
    INT <--> IGW
    IGW <-->|"rota 0.0.0.0/0<br>(serne-rt-publica)"| EC2
    EC2 -.->|"5432 (só se usar RDS)"| RDS
```

- **VPC própria** com duas subnets. A pública tem rota para a internet pelo Internet Gateway. A privada só tem a rota local, então nada nela é acessível de fora.
- **EC2 na subnet pública**, com Elastic IP para o endereço não mudar quando a máquina reinicia. O domínio `serne-3-128-74-84.sslip.io` aponta para esse IP.
- **Subnet privada e `serne-db`** ficam prontos para um banco separado (RDS). Hoje o banco é SQLite dentro da EC2, que dá conta de um protótipo e não gasta créditos. Para trocar, basta criar o RDS na subnet privada e preencher o `DATABASE_URL` no `.env`, sem mudar código.

### Regras dos Security Groups

| Security Group | Entrada | Saída |
|---|---|---|
| `serne-app` (EC2) | 80 e 443 de qualquer lugar; 22 só do IP de quem administra | 443 (Gemini e pacotes), 80 (apt), 5432 só para o `serne-db` |
| `serne-db` (RDS) | 5432 só a partir do `serne-app` | nenhuma |

A regra padrão de saída (tudo liberado) foi removida. A porta 8000 do Gunicorn não está aberta: ele só escuta em `127.0.0.1`, então só o Nginx chega nele.

## 3. Dentro da EC2

| Peça | Arquivo | O que faz |
|---|---|---|
| Nginx | [`deploy/nginx-https.conf`](../deploy/nginx-https.conf) | HTTPS com certificado do Let's Encrypt, redireciona HTTP e o IP para o domínio, limite de 55 MB por requisição, entrega `/static/` e `/media/` |
| Certbot | [`deploy/https.sh`](../deploy/https.sh) | pede e renova o certificado sozinho (`certbot.timer`) |
| Gunicorn | [`deploy/gunicorn.conf.py`](../deploy/gunicorn.conf.py) | 3 workers em `127.0.0.1:8000`, timeout de 120 s |
| systemd | [`deploy/serne.service`](../deploy/serne.service) | sobe o Gunicorn com a máquina e reinicia se ele cair |
| Instalação | [`deploy/setup.sh`](../deploy/setup.sh) | instala tudo do zero numa EC2 nova |
| Atualização | [`deploy/update.sh`](../deploy/update.sh) | `git pull`, dependências, `migrate`, `collectstatic` e reinício |
| Saúde | `/health/` | responde `ok` se o Django e o banco estão de pé |

Os segredos (chave do Django e chave do Gemini) ficam só no `.env` do servidor, fora do Git. Os logs da aplicação vão para `/var/log/serne/`.

## 4. Código

O projeto é um Django só, dividido em apps:

| App | Responsabilidade | Requisitos |
|---|---|---|
| `accounts` | usuário, cadastro, login, perfil e troca de senha | RF-001, RF-006 |
| `documents` | upload, validação, extração de texto e listagem dos PDFs | RF-002, RF-003 |
| `summaries` | geração e listagem dos resumos, integração com o Gemini (`llm_service.py`) | RF-004, RF-005, RF-TEC-001 |
| `core` | landing page, dashboard, `/health/` e páginas de erro | RF-006 |
| `config` | configurações, URLs e WSGI | |

As páginas são templates do Django com Bootstrap 5. O JavaScript é pouco e só melhora a tela: arrastar e soltar o PDF, barrar arquivo acima de 50 MB antes de enviar, prévia da foto de perfil e mostrar/esconder a senha.

## 5. Banco de dados

```mermaid
erDiagram
    USER ||--o{ DOCUMENT : envia
    USER ||--o{ SUMMARY : gera
    DOCUMENT }o--o{ SUMMARY : "resumido em"

    USER {
        string username
        string full_name
        string email "único"
        string password "hash"
        image avatar "opcional"
        text bio "opcional"
        datetime date_joined "automático"
    }
    DOCUMENT {
        string original_name
        file file "private_storage"
        int size
        int page_count
        text extracted_text
        datetime uploaded_at
    }
    SUMMARY {
        string kind "single ou multi"
        text content "markdown"
        string model_name
        int duration_ms
        datetime created_at
    }
```

- O **texto do PDF é extraído uma vez**, no upload, e fica no banco. Gerar um resumo não precisa abrir o PDF de novo.
- Um **resumo individual** liga a um documento; um **integrado** liga a vários (por isso a relação muitos-para-muitos).
- O **tempo de cada resumo** (`duration_ms`) fica guardado. É daí que o dashboard tira a média e a porcentagem abaixo de 30 s.
- Ao apagar um documento, o arquivo também sai do disco. Ao apagar um usuário, os documentos e resumos dele vão junto.

## 6. Fluxo do upload

```mermaid
sequenceDiagram
    actor U as Usuário
    participant B as Navegador
    participant N as Nginx
    participant D as Django
    participant S as private_storage
    U->>B: escolhe o PDF
    B->>B: passa de 50 MB? avisa e não envia
    B->>N: POST /documentos/enviar/
    N->>N: passa de 55 MB? recusa (413)
    N->>D: repassa
    D->>D: extensão .pdf, até 50 MB, não vazio, cabeçalho de PDF
    D->>S: salva com nome aleatório na pasta do usuário
    D->>D: PyMuPDF extrai texto e conta páginas
    alt PDF ilegível ou com senha
        D->>S: apaga o arquivo
        D-->>B: mensagem de erro no formulário
    else ok
        D-->>B: página do documento
    end
```

O formato é conferido pelo conteúdo, não só pela extensão: um arquivo renomeado para `.pdf` é recusado. PDF escaneado (só imagem) é aceito, mas o sistema avisa que não vai dar para resumir.

## 7. Fluxo do resumo

```mermaid
sequenceDiagram
    actor U as Usuário
    participant D as Django
    participant L as llm_service
    participant G as Gemini
    U->>D: POST gerar resumo (um ou vários documentos)
    D->>D: confere se os documentos são do usuário
    D->>L: texto (ou textos) dos documentos
    L->>L: corta em até 400 mil caracteres
    L->>G: uma chamada só, prazo total de 25 s
    opt erro 5xx e ainda sobram 5 s
        L->>G: tenta de novo dentro do mesmo prazo
    end
    G-->>L: resumo em markdown
    L-->>D: texto, modelo e tempo
    D->>D: salva o Summary
    D-->>U: página do resumo
```

- **Prazo de 25 s para tudo**, contando a segunda tentativa. Assim o usuário nunca espera mais que isso e sobra folga para os 30 s pedidos. Nas medições o maior tempo foi 23 s ([`tempos.md`](tempos.md)).
- **Documento longo vai numa chamada só**, cortado em 400 mil caracteres (umas 130 páginas cheias), em vez de dividir em pedaços e fazer várias chamadas, o que estourava o tempo.
- **Resumo integrado** reaproveita o último resumo individual de cada documento, se existir, e divide o limite de caracteres entre os documentos.
- **Erros viram mensagens claras**: limite de uso atingido (429), IA demorou demais, chave inválida, resposta bloqueada ou vazia. Nenhum erro do Gemini derruba a página.
- O resumo é exibido em markdown convertido para HTML e limpo com `nh3`, para o texto da IA não conseguir injetar HTML ou script na página.

## 8. Segurança

| O quê | Como |
|---|---|
| Senhas | hash do Django (PBKDF2) e validadores de senha fraca |
| Dados em trânsito | HTTPS com HSTS; cookies de sessão e CSRF só por HTTPS |
| Formulários | proteção CSRF em todos os POST |
| Acesso aos dados | toda consulta filtra pelo dono; documento ou resumo de outro usuário dá 404 |
| PDFs | ficam em `private_storage/`, sem URL pública; só saem pela view que confere o dono |
| Servidor | `DEBUG=False`, Gunicorn só em `127.0.0.1`, SSH só de um IP, saída da EC2 limitada |
| Segredos | só no `.env` do servidor, que não vai para o Git |
| Página | `X-Frame-Options`, `nosniff` e HTML do resumo sanitizado |
