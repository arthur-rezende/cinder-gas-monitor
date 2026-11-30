"""Pool de conexões PostgreSQL compartilhado pelo repositório."""
from contextlib import contextmanager

import psycopg2
from psycopg2.pool import ThreadedConnectionPool


def criar_pool(database_url: str, minimo: int = 1, maximo: int = 10):
    if not database_url:
        raise ValueError(
            "DATABASE_URL não configurada. Defina a conexão PostgreSQL em backend/.env."
        )
    return ThreadedConnectionPool(
        minconn=minimo,
        maxconn=maximo,
        dsn=database_url,
        connect_timeout=10,
        application_name="cinder-gas-monitor",
    )


@contextmanager
def obter_conexao(pool):
    conexao = pool.getconn()
    try:
        yield conexao
        conexao.commit()
    except Exception:
        conexao.rollback()
        raise
    finally:
        pool.putconn(conexao)
