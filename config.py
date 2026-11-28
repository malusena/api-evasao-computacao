import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import URL


# le as variaveis do arquivo .env (ver .env.example)
load_dotenv()


def criar_engine():
    url = os.getenv("DATABASE_URL")
    if not url:
        # URL.create trata senhas com caracteres especiais (#, @, /...)
        url = URL.create(
            "postgresql",
            username=os.getenv("POSTGRES_USER", "postgres"),
            password=os.environ["POSTGRES_PASSWORD"],
            host=os.getenv("POSTGRES_HOST", "localhost"),
            port=int(os.getenv("POSTGRES_PORT", "5433")),
            database=os.getenv("POSTGRES_DB", "pesquisa_evasao"),
        )
    return create_engine(url)
