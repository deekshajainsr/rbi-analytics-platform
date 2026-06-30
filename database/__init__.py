"""
database
========
PostgreSQL persistence layer for the RBI Analytics Platform.

Public API
----------
Base           — SQLAlchemy declarative base (all models inherit from this)
get_engine     — create / return the SQLAlchemy engine from yaml config
get_session    — context-managed session factory
BulkLoader     — bulk-upsert Parquet data into PostgreSQL
AnalyticsExporter — export PostgreSQL tables back to Parquet
"""

from .base import Base
from .session import get_engine, get_session, load_config

__all__ = ["Base", "get_engine", "get_session", "load_config"]

__version__ = "1.0.0"
