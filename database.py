
import os
from dotenv import load_dotenv
from pymongo import MongoClient
from gridfs import GridFSBucket

# Load environment variables
load_dotenv()

# Read MongoDB connection string
MONGODB_URI = os.getenv("MONGODB_URI")

if not MONGODB_URI:
    raise ValueError("MONGODB_URI is missing from .env file")

# Create MongoDB connection
client = MongoClient(
    MONGODB_URI,
    serverSelectionTimeoutMS=5000
)

# Select database
db = client["real_estate_db"]

# GridFS bucket for property images
fs_bucket = GridFSBucket(db, bucket_name="property_images")


# Test database connection
def test_connection():
    try:
        client.admin.command("ping")
        print("MongoDB Connected Successfully!")
        return True

    except Exception as error:
        print("MongoDB Connection Failed:", error)
        return False
