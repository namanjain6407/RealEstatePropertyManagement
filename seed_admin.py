import getpass
from datetime import datetime, timezone

from werkzeug.security import generate_password_hash
from pymongo.errors import DuplicateKeyError, PyMongoError

from database import db


def create_admin():
    print("=" * 45)
    print("        Initial Admin Account Setup          ")
    print("=" * 45)

    try:
        # Prompt for admin name
        name = input("Enter Admin Name: ").strip()
        if not name:
            print("Error: Name cannot be empty.")
            return

        # Prompt for admin email
        email = input("Enter Admin Email: ").strip().lower()
        if not email:
            print("Error: Email cannot be empty.")
            return

        # Prompt for password
        password = getpass.getpass("Enter Admin Password: ").strip()
        if not password:
            print("Error: Password cannot be empty.")
            return

        if len(password) < 8:
            print("Error: Password must contain at least 8 characters.")
            return

        confirm_password = getpass.getpass("Confirm Admin Password: ").strip()
        if password != confirm_password:
            print("Error: Passwords do not match.")
            return

        users_collection = db["users"]

        # Check if email already exists
        existing_user = users_collection.find_one({"email": email})
        if existing_user:
            print(f"Error: A user with email '{email}' already exists.")
            return

        # Hash password securely
        password_hash = generate_password_hash(password)

        # Prepare admin document
        admin_data = {
            "name": name,
            "email": email,
            "password_hash": password_hash,
            "role": "Admin",
            "status": "Active",
            "created_at": datetime.now(timezone.utc)
        }

        # Insert into MongoDB users collection
        result = users_collection.insert_one(admin_data)
        print("\nSuccess: Admin account created successfully!")
        print(f"Admin User ID: {result.inserted_id}")
        print(f"Admin Email  : {email}")

    except DuplicateKeyError:
        print(f"\nError: A user with email '{email}' already exists.")

    except PyMongoError as error:
        print(f"\nDatabase Error: {error}")

    except KeyboardInterrupt:
        print("\nOperation cancelled by user.")

    except Exception as error:
        print(f"\nUnexpected Error: {error}")


if __name__ == "__main__":
    create_admin()
