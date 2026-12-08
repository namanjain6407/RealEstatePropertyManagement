import getpass
from werkzeug.security import generate_password_hash
from pymongo.errors import PyMongoError

from database import db


def reset_admin_password():
    print("=" * 45)
    print("        Reset Admin Account Password         ")
    print("=" * 45)

    try:
        # Prompt for admin email
        email = input("Enter Admin Email: ").strip().lower()
        if not email:
            print("Error: Email cannot be empty.")
            return

        users_collection = db["users"]

        # Find existing Admin user
        admin_user = users_collection.find_one({"email": email, "role": "Admin"})
        if not admin_user:
            print(f"Error: No Admin account found with email '{email}'.")
            return

        # Prompt for new password and confirmation
        new_password = getpass.getpass("Enter New Password (min 12 chars): ").strip()
        if not new_password:
            print("Error: Password cannot be empty.")
            return

        if len(new_password) < 12:
            print("Error: Password must contain at least 12 characters.")
            return

        confirm_password = getpass.getpass("Confirm New Password: ").strip()
        if new_password != confirm_password:
            print("Error: Passwords do not match.")
            return

        # Generate secure hash
        password_hash = generate_password_hash(new_password)

        # Update only the password_hash field
        result = users_collection.update_one(
            {"_id": admin_user["_id"], "role": "Admin"},
            {"$set": {"password_hash": password_hash}}
        )

        if result.modified_count == 1:
            print("\nSuccess: Admin password updated successfully!")
            print(f"Admin Email: {email}")
        else:
            print("\nWarning: No changes were applied.")

    except PyMongoError as error:
        print(f"\nDatabase Error: {error}")

    except KeyboardInterrupt:
        print("\nOperation cancelled by user.")

    except Exception as error:
        print(f"\nUnexpected Error: {error}")


if __name__ == "__main__":
    reset_admin_password()
