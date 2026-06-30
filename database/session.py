"""
session.py
==========
Engine and session factory.  Reads connection parameters from
``config/database.yaml`` and exposes a context-managed session.

PostgreSQL schema support
-------------------------
If ``connection.schema`` is not ``public``, every connection will execute
``SET search_path TO <schema>`` so that all DDL and DML operations target
the configured schema without requiring an explicit schema prefix in every
statement.
"""

from __future__ import annotations

import logging
import os
from contextlib import contextmanager
from pathlib import Path
from typing import Generator

import yaml
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine, URL
from sqlalchemy.orm import Session, sessionmaker

logger = logging.getLogger(__name__)

_DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "config" / "database.yaml"


# ---------------------------------------------------------------------------
# Config loading
# ---------------------------------------------------------------------------

def load_config(config_path: Path = _DEFAULT_CONFIG) -> dict:
    """Load and return the database YAML configuration."""
    with config_path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _build_url(cfg: dict) -> URL:
    """Build a psycopg3 SQLAlchemy connection URL.

    Environment variables take precedence over database.yaml so the same
    image works in every environment (local, Docker, cloud) without
    rebuilding.  Override any field via:

        DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD

    URL.create() percent-encodes the password automatically so special
    characters (@, !, #, etc.) are never misinterpreted as URL delimiters.
    """
    c = cfg["connection"]
    return URL.create(
        drivername="postgresql+psycopg",
        username=os.environ.get("DB_USER",     c["username"]),
        password=os.environ.get("DB_PASSWORD", c["password"]),
        host=    os.environ.get("DB_HOST",     c["host"]),
        port=int(os.environ.get("DB_PORT",     c["port"])),
        database=os.environ.get("DB_NAME",     c["database"]),
    )


# ---------------------------------------------------------------------------
# Engine factory
# ---------------------------------------------------------------------------

def get_engine(config_path: Path = _DEFAULT_CONFIG) -> Engine:
    """
    Create a SQLAlchemy engine using psycopg3.

    If ``connection.schema`` is not ``public``, installs a connect-time
    event that sets the PostgreSQL search_path for every connection in
    the pool.
    """
    cfg    = load_config(config_path)
    url    = _build_url(cfg)
    schema = os.environ.get("DB_SCHEMA", cfg["connection"].get("schema", "public"))

    engine = create_engine(
        url,
        pool_pre_ping=True,     # validate connections before use
        echo=False,
    )

    if schema != "public":
        # Set search_path so all statements land in the right schema without
        # needing to prefix every table name.
        @event.listens_for(engine, "connect")
        def _set_search_path(dbapi_conn, _record):
            with dbapi_conn.cursor() as cur:
                cur.execute(f"SET search_path TO {schema}")

        logger.info("Engine: search_path set to schema '%s'", schema)

    logger.debug("Engine created: %s@%s/%s", cfg["connection"]["username"],
                 cfg["connection"]["host"], cfg["connection"]["database"])
    return engine


# ---------------------------------------------------------------------------
# Session factory
# ---------------------------------------------------------------------------

def get_session_factory(engine: Engine) -> sessionmaker:
    """Return a sessionmaker bound to *engine*."""
    return sessionmaker(bind=engine, expire_on_commit=False)


@contextmanager
def get_session(
    engine: Engine,
) -> Generator[Session, None, None]:
    """
    Context manager that yields a SQLAlchemy Session and handles
    commit / rollback automatically.

    Usage::

        with get_session(engine) as session:
            session.execute(...)
    """
    factory = get_session_factory(engine)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Schema bootstrap
# ---------------------------------------------------------------------------

def ensure_schema(engine: Engine, schema: str) -> None:
    """Create the PostgreSQL schema if it does not already exist."""
    if schema == "public":
        return
    with engine.connect() as conn:
        conn.execute(text(f"CREATE SCHEMA IF NOT EXISTS {schema}"))
        conn.commit()
    logger.info("Schema '%s' ensured", schema)
