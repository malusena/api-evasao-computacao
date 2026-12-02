# API de Dados: Rotas e Pesquisas

A API em FastAPI (`api.py`) entrega os dados dos cursos de Computação do INEP (2009-2024) em JSON, sem necessidade de token. Todas as rotas são de leitura (`GET`).

Com a API no ar, a documentação interativa fica em `/docs`: cada rota pode ser testada pelo navegador, preenchendo os filtros e clicando em **Try it out → Execute**.

| Rota | O que retorna |
| :--- | :--- |
| `/dados` | Registros dos cursos (um por ano, instituição e curso), com filtros e paginação. |
| `/pesquisa/instituicoes?nome=` | Instituições cujo nome ou sigla contém o texto pesquisado. |
| `/pesquisa/instituicoes/{codigo_ies}` | Evolução anual de uma instituição: cursos, ingressantes, matrículas, concluintes, trancados e desvinculados. |
| `/estatisticas/{ano}` | Totais nacionais de matrículas, desvinculados e concluintes no ano. |

> Desvinculados são um fluxo anual e matrículas, um estoque: os dois não devem ser divididos para obter uma taxa de evasão (ver [Visão Geral](01_visao_geral.md)).

## `/dados`

Filtros (todos opcionais, combináveis):

| Parâmetro | Exemplo | Descrição |
| :--- | :--- | :--- |
| `ano` | `2024` | Ano do Censo (2009 a 2024). |
| `codigo_ies` | `14408` | Código da instituição no INEP (obtido em `/pesquisa/instituicoes`). |
| `rede` | `Pública` | `Pública` ou `Privada`. |
| `modalidade` | `Presencial` | `Presencial` ou `EaD`. |
| `grau` | `Bacharelado` | `Bacharelado`, `Tecnológico` ou `Licenciatura`. |
| `limite` | `100` | Registros por página (padrão 100, máximo 1000). |
| `pagina` | `1` | Número da página. |

Exemplo: cursos da rede pública em 2024, dois por página.

```
/dados?ano=2024&rede=Pública&limite=2
```

```json
{
  "total": 825,
  "pagina": 1,
  "limite": 2,
  "filtros": {"ano": 2024, "rede": "Pública"},
  "dados": [
    {
      "ano": 2024,
      "codigo_ies": "1",
      "instituicao": "UNIVERSIDADE FEDERAL DE MATO GROSSO",
      "sigla": "UFMT",
      "codigo_curso": "112846",
      "curso": "Ciência Da Computação",
      "grau": "Bacharelado",
      "modalidade": "Presencial",
      "rede": "Pública",
      "ufs": "MT",
      "vagas": 46,
      "inscritos": 100,
      "ingressantes": 41,
      "matriculas": 126,
      "concluintes": 8,
      "trancados": 116,
      "desvinculados": 11,
      "transferidos": 2
    }
  ]
}
```

`total` é a quantidade de registros que atendem aos filtros; para percorrer todos, aumente `pagina`.

## `/pesquisa/instituicoes`

Busca pelo nome ou pela sigla, sem diferenciar maiúsculas, acentos e pontuação (o INEP escreve os nomes com ou sem acento, conforme o ano). Retorna até 50 instituições, com o nome e a sigla mais recentes.

```
/pesquisa/instituicoes?nome=unb
/pesquisa/instituicoes?nome=brasilia
/pesquisa/instituicoes?nome=IFB
```

```json
{
  "busca": "unb",
  "encontradas": 1,
  "instituicoes": [
    {
      "codigo_ies": "2",
      "instituicao": "UNIVERSIDADE DE BRASÍLIA",
      "sigla": "UNB",
      "cursos": 3,
      "primeiro_ano": 2009,
      "ultimo_ano": 2024
    }
  ]
}
```

## `/pesquisa/instituicoes/{codigo_ies}`

Evolução ano a ano de uma instituição. Exemplo com o IFB (código `14408`):

```
/pesquisa/instituicoes/14408
```

```json
{
  "codigo_ies": "14408",
  "instituicao": "INSTITUTO FEDERAL DE EDUCAÇÃO, CIENCIA E TECNOLOGIA DE BRASILIA",
  "sigla": "IFB",
  "anos": [
    {"ano": 2016, "cursos": 1, "ingressantes": 1, "matriculas": 32, "concluintes": 0, "trancados": 1, "desvinculados": 0},
    {"ano": 2017, "cursos": 2, "ingressantes": 85, "matriculas": 119, "concluintes": 0, "trancados": 3, "desvinculados": 9}
  ]
}
```

Código inexistente retorna erro `404`.

## `/estatisticas/{ano}`

```
/estatisticas/2024
```

```json
{"ano": 2024, "total_matriculas": 860791, "total_desvinculados": 315838, "total_concluintes": 106157}
```

## Rodar a API

No computador local ou no servidor, com o `.env` configurado e os dados carregados:

```bash
uvicorn api:app --host 0.0.0.0 --port 8080
```

A API fica em `http://<endereço>:8080` e a documentação interativa em `http://<endereço>:8080/docs`. A porta `8080` evita conflito com a `8000`, padrão do Django. No servidor, a API roda como serviço do sistema e liga sozinha (ver [Instalação no Servidor](04_servidor.md)).

## Criando novas rotas

Cada rota é uma função em `api.py` com o decorador `@app.get("/caminho")`. Os parâmetros da função viram filtros da URL e aparecem sozinhos em `/docs`. Os valores recebidos devem ir para o SQL sempre como parâmetros (`:nome`), nunca colados no texto da consulta, para evitar injeção de SQL. As rotas `/dados` e `/pesquisa/instituicoes` servem de modelo.

Para consultas mais elaboradas (qualquer combinação de métricas e recortes), use a API do Cube: [Cube, API REST e Power BI](03_cube_e_power_bi.md).
