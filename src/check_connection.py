"""Create the project database if it is missing, then confirm we can connect."""
import os

from psycopg import sql

from db import connect


def main():
    # Connect to the built-in "postgres" database first: ours may not exist yet.
    conn = connect(dbname="postgres")
    conn.autocommit = True  # CREATE DATABASE cannot run inside a transaction
    with conn:
        name = os.getenv("PGDATABASE", "retail_analytics")
        exists = conn.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (name,)
        ).fetchone()
        if not exists:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
            print(f"Created database {name}")

    with connect() as conn:
        db, version = conn.execute(
            "SELECT current_database(), current_setting('server_version')"
        ).fetchone()
        print(f"Connected to {db} on PostgreSQL {version}")


if __name__ == "__main__":
    main()
