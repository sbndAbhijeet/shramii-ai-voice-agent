
from backend.database.postgres import check_postgres
from backend.database.mongodb import check_mongodb

def main():
    try:
        database = check_postgres()
        print(f"PostgreSQL connected: {database}")
    except Exception as e:
        print(f"PostgreSQL error: {e}")

    try:
        check_mongodb()
        print("MongoDB connected successfully!")
    except Exception as e:
        print(f"MongoDB error: {e}")


if __name__ == "__main__":
    main()
