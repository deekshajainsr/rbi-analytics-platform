"""
base.py
=======
SQLAlchemy declarative base shared by all ORM models.

All table models inherit from ``Base``.  The MetaData object is defined here
so that ``Base.metadata.create_all(engine)`` and ``Base.metadata.drop_all(engine)``
can reference every table in one call.
"""

from __future__ import annotations

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """
    SQLAlchemy 2.x declarative base for all RBI Analytics ORM models.

    Usage::

        from database.base import Base
        from database.models import *          # registers all tables
        Base.metadata.create_all(engine)       # DDL
    """
