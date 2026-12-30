"""Launch a local phone demo in a new isolated PostgreSQL schema."""
import os
from uuid import uuid4

from sqlalchemy import text
import uvicorn


def main():
    from backend.database.postgres import engine
    from backend.database.models import Base
    from scripts.seed_data import seed_database

    schema = "phone_demo_" + uuid4().hex
    with engine.begin() as db:
        db.execute(text(f"CREATE SCHEMA {schema}"))
    engine.dispose()
    os.environ["PGOPTIONS"] = f"-c search_path={schema}"
    os.environ["SHRAMII_DEMO_SCHEMA"] = schema
    with engine.begin() as db:
        if db.scalar(text("select current_schema()")) != schema:
            raise RuntimeError("Cannot isolate demo; refusing to seed.")
        Base.metadata.create_all(db)
    seed_database()
    print(f"Local demo schema: {schema}. Original visits unchanged.")
    uvicorn.run("backend.api.phone:app", host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
