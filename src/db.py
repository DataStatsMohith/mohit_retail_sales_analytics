"""Database connection settings, read from .env so no password is in the code."""
import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def connect(dbname=None):
    """Connect to PostgreSQL. Pass dbname to override PGDATABASE."""
    load_dotenv(PROJECT_ROOT / ".env")
    if not os.getenv("PGPASSWORD"):
        raise SystemExit("PGPASSWORD is empty. Copy .env.example to .env and fill it in.")
    return psycopg.connect(
        host=os.getenv("PGHOST", "localhost"),
        port=os.getenv("PGPORT", "5432"),
        dbname=dbname or os.getenv("PGDATABASE", "retail_analytics"),
        user=os.getenv("PGUSER", "postgres"),
        password=os.getenv("PGPASSWORD"),
    )
