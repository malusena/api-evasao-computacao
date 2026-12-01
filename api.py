# API em FastAPI com rotas simples de consulta (sem token).
# documentacao interativa em /docs. para consultas mais completas, ver a API
# do Cube (docs/03_cube_e_power_bi.md)
import unicodedata

from fastapi import FastAPI, HTTPException, Query
from sqlalchemy import text

from config import criar_engine


# inicializa a API
app = FastAPI(
    title="API - Evasão em Ciência da Computação",
    description=(
        "API para análise de dados do Censo da Educação Superior (INEP, 2009-2024), "
        "cursos de Computação. Desvinculados são um fluxo anual e não devem ser "
        "divididos pelas matrículas para obter uma taxa de evasão."
    ),
)

# conexão com o banco (configurada no .env)
engine = criar_engine()

# filtros aceitos em /dados -> coluna da tabela bruto.inep_computacao
FILTROS_DADOS = {
    "ano": "nu_ano_censo",
    "codigo_ies": "co_ies",
    "rede": "ds_tp_rede",
    "modalidade": "ds_tp_modalidade_ensino",
    "grau": "ds_tp_grau_academico",
}


# o INEP escreve os nomes ora com acento (BRASÍLIA), ora sem (BRASILIA), conforme o ano.
# a busca compara os dois lados em maiusculas, sem acento e sem pontuacao
NOME_SIMPLIFICADO = "translate(upper(no_ies), 'ÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÇ,.-', 'AAAAAEEEEIIIIOOOOOUUUUC')"


def simplificar(texto):
    sem_acento = "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")
    return "".join(c for c in sem_acento.upper() if c not in ",.-")


@app.get("/")
def raiz():
    return {
        "mensagem": "API da pesquisa rodando com sucesso!",
        "documentacao": "/docs",
        "rotas": ["/dados", "/pesquisa/instituicoes", "/pesquisa/instituicoes/{codigo_ies}", "/estatisticas/{ano}"],
    }


@app.get("/dados", summary="Dados dos cursos de Computação em JSON")
def listar_dados(
    ano: int | None = Query(None, description="Ano do Censo, de 2009 a 2024", examples=[2024]),
    codigo_ies: str | None = Query(None, description="Código da instituição no INEP", examples=["14408"]),
    rede: str | None = Query(None, description="Pública ou Privada", examples=["Pública"]),
    modalidade: str | None = Query(None, description="Presencial ou EaD", examples=["Presencial"]),
    grau: str | None = Query(None, description="Bacharelado, Tecnológico ou Licenciatura", examples=["Bacharelado"]),
    limite: int = Query(100, ge=1, le=1000, description="Registros por página (máximo 1000)"),
    pagina: int = Query(1, ge=1, description="Número da página"),
):
    valores = {"ano": ano, "codigo_ies": codigo_ies, "rede": rede, "modalidade": modalidade, "grau": grau}
    condicoes = [f"{FILTROS_DADOS[nome]} = :{nome}" for nome, valor in valores.items() if valor is not None]
    parametros = {nome: valor for nome, valor in valores.items() if valor is not None}
    where = ("WHERE " + " AND ".join(condicoes)) if condicoes else ""

    query = text(f"""
        SELECT
            nu_ano_censo AS ano,
            co_ies AS codigo_ies,
            no_ies AS instituicao,
            sg_ies AS sigla,
            co_curso AS codigo_curso,
            no_curso AS curso,
            ds_tp_grau_academico AS grau,
            ds_tp_modalidade_ensino AS modalidade,
            ds_tp_rede AS rede,
            sg_uf_lista AS ufs,
            qt_vg_total AS vagas,
            qt_inscrito_total AS inscritos,
            qt_ing AS ingressantes,
            qt_mat AS matriculas,
            qt_conc AS concluintes,
            qt_sit_trancada AS trancados,
            qt_sit_desvinculado AS desvinculados,
            qt_sit_transferido AS transferidos
        FROM bruto.inep_computacao
        {where}
        ORDER BY nu_ano_censo, co_ies, co_curso
        LIMIT :limite OFFSET :deslocamento
    """)
    contagem = text(f"SELECT COUNT(*) FROM bruto.inep_computacao {where}")

    with engine.connect() as conn:
        total = conn.execute(contagem, parametros).scalar()
        linhas = conn.execute(
            query, {**parametros, "limite": limite, "deslocamento": (pagina - 1) * limite}
        ).mappings().all()

    return {
        "total": total,
        "pagina": pagina,
        "limite": limite,
        "filtros": parametros,
        "dados": [dict(linha) for linha in linhas],
    }


@app.get("/pesquisa/instituicoes", summary="Pesquisar instituições pelo nome ou sigla")
def pesquisar_instituicoes(
    nome: str = Query(..., min_length=2, description="Parte do nome ou da sigla", examples=["brasilia"]),
):
    # nome e sigla = os do ano mais recente da instituicao
    query = text(f"""
        SELECT
            co_ies AS codigo_ies,
            (ARRAY_AGG(no_ies ORDER BY nu_ano_censo DESC))[1] AS instituicao,
            (ARRAY_AGG(sg_ies ORDER BY nu_ano_censo DESC))[1] AS sigla,
            COUNT(DISTINCT co_curso) AS cursos,
            MIN(nu_ano_censo) AS primeiro_ano,
            MAX(nu_ano_censo) AS ultimo_ano
        FROM bruto.inep_computacao
        WHERE co_ies IN (
            SELECT co_ies FROM bruto.inep_computacao
            WHERE {NOME_SIMPLIFICADO} LIKE :busca OR upper(sg_ies) LIKE :busca
        )
        GROUP BY co_ies
        ORDER BY 2
        LIMIT 50
    """)

    with engine.connect() as conn:
        linhas = conn.execute(query, {"busca": f"%{simplificar(nome)}%"}).mappings().all()

    return {"busca": nome, "encontradas": len(linhas), "instituicoes": [dict(linha) for linha in linhas]}


@app.get("/pesquisa/instituicoes/{codigo_ies}", summary="Evolução anual de uma instituição")
def evolucao_instituicao(codigo_ies: str):
    query = text("""
        SELECT
            nu_ano_censo AS ano,
            COUNT(*) AS cursos,
            SUM(qt_ing) AS ingressantes,
            SUM(qt_mat) AS matriculas,
            SUM(qt_conc) AS concluintes,
            SUM(qt_sit_trancada) AS trancados,
            SUM(qt_sit_desvinculado) AS desvinculados
        FROM bruto.inep_computacao
        WHERE co_ies = :codigo_ies
        GROUP BY nu_ano_censo
        ORDER BY nu_ano_censo
    """)
    nome = text("SELECT no_ies, sg_ies FROM bruto.inep_computacao WHERE co_ies = :codigo_ies ORDER BY nu_ano_censo DESC LIMIT 1")

    with engine.connect() as conn:
        instituicao = conn.execute(nome, {"codigo_ies": codigo_ies}).mappings().first()
        linhas = conn.execute(query, {"codigo_ies": codigo_ies}).mappings().all()

    if not instituicao:
        raise HTTPException(status_code=404, detail="Instituição não encontrada. Use /pesquisa/instituicoes para buscar o código.")

    return {
        "codigo_ies": codigo_ies,
        "instituicao": instituicao["no_ies"],
        "sigla": instituicao["sg_ies"],
        "anos": [dict(linha) for linha in linhas],
    }


@app.get("/estatisticas/{ano}", summary="Totais nacionais de um ano")
def obter_estatisticas_por_ano(ano: int):
    # desvinculados e um fluxo anual, nao uma taxa de evasao (ver docs/01_visao_geral.md)
    query = text("""
        SELECT
            nu_ano_censo AS ano,
            SUM(qt_mat) AS total_matriculas,
            SUM(qt_sit_desvinculado) AS total_desvinculados,
            SUM(qt_conc) AS total_concluintes
        FROM bruto.inep_computacao
        WHERE nu_ano_censo = :ano
        GROUP BY nu_ano_censo;
    """)

    with engine.connect() as conn:
        resultado = conn.execute(query, {"ano": ano}).mappings().first()

    if resultado:
        return dict(resultado)

    raise HTTPException(status_code=404, detail="Nenhum dado encontrado para o ano informado. Tente um ano entre 2009 e 2024.")
