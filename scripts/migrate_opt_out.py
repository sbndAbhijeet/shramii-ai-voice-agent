"""Add customer-level call suppression to an existing demo database."""

from sqlalchemy import text

from backend.database.postgres import engine


if __name__ == "__main__":
    with engine.begin() as db:
        db.execute(text("""
            ALTER TABLE customers
            ADD COLUMN IF NOT EXISTS do_not_call boolean NOT NULL DEFAULT false
        """))
    print("Customer opt-out column ready.")
