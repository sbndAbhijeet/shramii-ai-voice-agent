
import os

from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

MONGODB_URL = os.getenv("MONGODB_URL")
MONGODB_DATABASE = os.getenv("MONGODB_DATABASE")

if not MONGODB_URL or not MONGODB_DATABASE:
    raise ValueError("MongoDB configuration missing")

# print("DEBUG URL:", repr(os.getenv("MONGODB_URL")))
# print("DEBUG connecting with:", 'mongodb://shramii_user:shramii_local_password@localhost:27017/?authSource=admin')

client = MongoClient(
    MONGODB_URL,
    serverSelectionTimeoutMS=5000
)

db = client[MONGODB_DATABASE]


def check_mongodb():
    return client.admin.command("ping")


def get_collection(name: str):
    return db[name]
