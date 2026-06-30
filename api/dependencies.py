"""
dependencies.py
===============
FastAPI dependency providers.

The SQLAlchemy engine is created once at startup (via lifespan in main.py)
and stored as a module-level singleton.  Every request gets a short-lived
session from get_db(), which commits on success and rolls back on exception.
"""

from __future__ import annotations

from typing import Generator

from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from database.session import get_engine as _make_engine, get_session_factory

_engine: Engine | None = None


def init_engine(config_path=None) -> Engine:
    """Create the engine and store it.  Called once from app lifespan."""
    global _engine
    kwargs = {"config_path": config_path} if config_path else {}
    _engine = _make_engine(**kwargs)
    return _engine


def get_engine() -> Engine:
    if _engine is None:
        raise RuntimeError("Engine not initialised — call init_engine() first")
    return _engine


def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency that yields a SQLAlchemy session per request.

    Usage::

        @router.get("/example")
        def example(db: Session = Depends(get_db)):
            ...
    """
    factory = get_session_factory(get_engine())
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
