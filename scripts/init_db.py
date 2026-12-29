
from backend.database.postgres import engine, Base

# Import models so SQLAlchemy registers all tables.
from backend.database.models import (
    Customer,
    Technician,
    Visit,
    WaitingList,
    CallResponse
)


def main():
    Base.metadata.create_all(bind=engine)

    print("Database schema created successfully!")

    for table in Base.metadata.sorted_tables:
        print(f"  Created/verified: {table.name}")


if __name__ == "__main__":
    main()
