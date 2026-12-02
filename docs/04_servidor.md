# Instalação no Servidor

Este guia instala o projeto no servidor da pesquisa (Ubuntu 24.04, hospedado na RNP). No servidor, o banco é o PostgreSQL que já está instalado na máquina (porta `15432`); só o Cube roda em Docker.

| Serviço | Porta no servidor | Quem usa |
| :--- | :--- | :--- |
| PostgreSQL | `15432` | Importador, Cube e BI conectado direto no banco |
| API REST do Cube | `4000` | Pesquisadores e o front-end |
| API SQL do Cube | `15433` | Power BI conectado ao Cube |
| API de dados (FastAPI) | `8080` | Consultas simples em JSON, sem token |

A porta da API SQL do Cube é `15433` no servidor porque a `15432` já é do PostgreSQL.

## 1. Acesso ao servidor

```bash
ssh -p 2222 <usuario>@<ip-publico-do-servidor>
```

Algumas redes (como o Wi-Fi da faculdade e certas operadoras de celular) aceitam a conexão na porta, mas bloqueiam o SSH: o erro é `Connection timed out` sem pedir senha. Nesse caso, ligue uma VPN antes (por exemplo, o Cloudflare WARP, gratuito) ou use outra rede.

## 2. Programas necessários

O servidor já tem Git, Python 3.12 e o cliente do PostgreSQL. Faltam o Docker e o módulo de ambientes virtuais do Python:

```bash
sudo apt update
sudo apt install -y docker.io docker-compose-v2 python3-venv
sudo usermod -aG docker $USER
```

Depois do último comando, saia (`exit`) e entre de novo no servidor, para o usuário passar a usar o Docker sem `sudo`. Para conferir:

```bash
docker compose version
```

## 3. Baixar o projeto

```bash
git clone https://github.com/malusena/api-evasao-computacao.git
cd api-evasao-computacao
```

## 4. Preparar o banco

Criar o banco `pesquisa_evasao` no PostgreSQL da máquina, com o usuário do projeto como dono:

```bash
sudo -u postgres psql -p 15432 -c "CREATE DATABASE pesquisa_evasao OWNER <usuario-do-banco>"
```

Criar os schemas `bruto` e `meta` (pede a senha do usuário do banco):

```bash
psql -h localhost -p 15432 -U <usuario-do-banco> -d pesquisa_evasao -f estrutura_banco.sql
```

## 5. Configuração (`.env`)

```bash
cp .env.example .env
nano .env
```

Valores para o servidor:

```
POSTGRES_DB=pesquisa_evasao
POSTGRES_USER=<usuario-do-banco>
POSTGRES_PASSWORD='<senha-do-usuario-do-banco>'
POSTGRES_HOST=localhost
POSTGRES_PORT=15432

CUBEJS_API_SECRET=<segredo longo>
CUBEJS_SQL_USER=powerbi
CUBEJS_SQL_PASSWORD='<senha para o Power BI>'
```

* Senhas com caracteres especiais (`#`, `@`, espaço) ficam **entre aspas simples**.
* Para gerar o `CUBEJS_API_SECRET`: `openssl rand -hex 32`.
* No `nano`, salve com `Ctrl+O`, Enter, e saia com `Ctrl+X`.
* O `.env` não vai para o GitHub e não deve ser compartilhado.

## 6. Carregar os dados

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python importar_planilhas.py
```

O fim esperado é `Concluido com exito`.

## 7. Subir o Cube

```bash
docker compose -f docker-compose.servidor.yml up -d
```

Para acompanhar a inicialização (sair com `Ctrl+C`):

```bash
docker compose -f docker-compose.servidor.yml logs -f
```

As linhas `Cube API server ... is listening on 4000` e `Cube SQL (pg) is listening on 0.0.0.0:15433` indicam que está pronto.

Teste no próprio servidor:

```bash
TOKEN=$(python gerar_token_cube.py)
curl -G localhost:4000/cubejs-api/v1/load -H "Authorization: $TOKEN" \
  --data-urlencode 'query={"measures":["inep_cursos.matriculas"],"dimensions":["inep_cursos.ano"]}'
```

No servidor, o Cube roda em modo de produção: a API exige token e o Playground fica desligado. Para ligar o Playground temporariamente, acrescente `CUBEJS_DEV_MODE=true` ao `.env` e rode o `up -d` de novo; desligue depois.

## 8. API de dados (FastAPI)

A API com as rotas de dados e pesquisa ([API de Dados](05_api_rotas.md)) roda como um serviço do sistema (`systemd`), na porta `8080`: liga junto com o servidor e religa sozinha se cair. O arquivo do serviço fica em `deploy/evasao-api.service`.

```bash
sudo cp deploy/evasao-api.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now evasao-api
```

Para conferir (`active (running)`; sair com `q`):

```bash
systemctl status evasao-api
```

Teste no próprio servidor:

```bash
curl localhost:8080/estatisticas/2024
```

| Ação | Comando |
| :--- | :--- |
| Reiniciar (depois de um `git pull` que mude o `api.py`) | `sudo systemctl restart evasao-api` |
| Parar | `sudo systemctl stop evasao-api` |
| Ver as mensagens da API | `journalctl -u evasao-api -n 50` |

O Cube não precisa disso: o Docker liga com o servidor e o `restart: unless-stopped` do `docker-compose.servidor.yml` religa o contêiner.

## 9. Acesso de leitura para o BI

Usuário só de leitura para quem conecta o BI direto no banco. O usuário do projeto não tem permissão para criar usuários, então isso é feito pelo administrador do PostgreSQL:

```bash
sudo -u postgres psql -p 15432 -d pesquisa_evasao
```

```sql
CREATE ROLE eduardo_bi LOGIN;
\password eduardo_bi
GRANT CONNECT ON DATABASE pesquisa_evasao TO eduardo_bi;
GRANT USAGE ON SCHEMA bruto, meta TO eduardo_bi;
GRANT SELECT ON ALL TABLES IN SCHEMA bruto, meta TO eduardo_bi;
ALTER DEFAULT PRIVILEGES FOR ROLE <usuario-do-banco> IN SCHEMA bruto, meta GRANT SELECT ON TABLES TO eduardo_bi;
```

* `\password eduardo_bi` pede a senha nova duas vezes, sem mostrá-la na tela; o `eduardo_bi` no comando é o nome do usuário, não a senha.
* O `FOR ROLE <usuario-do-banco>` mantém o acesso às tabelas que o importador recriar.
* Sair do `psql` com `\q`.

Para testar a leitura (deve responder 43477) e o bloqueio de escrita (deve dar `permission denied`):

```bash
psql -h localhost -p 15432 -U eduardo_bi -d pesquisa_evasao -c "SELECT COUNT(*) FROM bruto.inep_computacao"
psql -h localhost -p 15432 -U eduardo_bi -d pesquisa_evasao -c "DELETE FROM meta.fontes"
```

O PostgreSQL do servidor já aceita conexões de fora com usuário e senha (regra `host all all 0.0.0.0 scram-sha-256`).

Dados de conexão para o BI: servidor (IP público), porta `15432`, banco `pesquisa_evasao`, usuário `eduardo_bi`.

## 10. Testar de fora

No PowerShell de um computador fora do servidor:

```bash
Test-NetConnection <ip-publico-do-servidor> -Port 15432
Test-NetConnection <ip-publico-do-servidor> -Port 4000
Test-NetConnection <ip-publico-do-servidor> -Port 15433
Test-NetConnection <ip-publico-do-servidor> -Port 8080
```

`TcpTestSucceeded : True` indica porta acessível. Uma porta fechada pela RNP pode ser usada por túnel SSH, por exemplo para o banco:

```bash
ssh -p 2222 -L 15432:localhost:15432 <usuario>@<ip-publico-do-servidor>
```

Com o túnel aberto, o BI conecta em `localhost:15432`. Da mesma forma, para a API de dados:

```bash
ssh -p 2222 -L 8080:localhost:8080 <usuario>@<ip-publico-do-servidor>
```

e a documentação abre no navegador em `http://localhost:8080/docs`.

## Atualizar depois

```bash
cd ~/api-evasao-computacao
git pull
source .venv/bin/activate
pip install -r requirements.txt
docker compose -f docker-compose.servidor.yml up -d
sudo systemctl restart evasao-api
python importar_planilhas.py   # só se as fontes mudaram
```
