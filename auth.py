
from datetime import datetime, timezone

from werkzeug.security import generate_password_hash, check_password_hash
from pymongo.errors import DuplicateKeyError

from database import db


# MongoDB collections
users_collection = db["users"]
agents_collection = db["agents"]


def register_user(name, email, password, role,
                  phone="", agency_name=""):

    # 1. Validate required fields
    if not name or not email or not password:
        return False, "All required fields must be filled."

    # 2. Validate role
    if role not in ["Buyer", "Agent"]:
        return False, "Invalid registration role."

    # 3. Validate password length
    if len(password) < 8:
        return False, "Password must contain at least 8 characters."

    # 4. Normalize email
    email = email.strip().lower()
    name = name.strip()

    if not name or not email:
        return False, "Name and email cannot be empty."

    # 5. Check existing email
    if users_collection.find_one({"email": email}):
        return False, "Email is already registered."

    # 6. Hash password
    password_hash = generate_password_hash(password)

    # 7. Set user status
    user_status = "Active" if role == "Buyer" else "Pending"

    # 8. Prepare user document
    user_data = {
        "name": name,
        "email": email,
        "password_hash": password_hash,
        "role": role,
        "status": user_status,
        "created_at": datetime.now(timezone.utc)
    }

    try:
        # 9. Save user in MongoDB
        result = users_collection.insert_one(user_data)

        # 10. Create agent profile if role is Agent
        if role == "Agent":
            try:
                agents_collection.insert_one({
                    "user_id": result.inserted_id,
                    "phone": phone.strip(),
                    "agency_name": agency_name.strip(),
                    "approval_status": "Pending",
                    "created_at": datetime.now(timezone.utc)
                })

            except Exception:
                # Remove incomplete user registration
                users_collection.delete_one({
                    "_id": result.inserted_id
                })
                raise

        return True, "Registration successful!"

    except DuplicateKeyError:
        return False, "Email is already registered."

    except Exception as error:
        print("Registration Error:", error)
        return False, "Registration failed. Please try again."


def login_user(email, password):
    # 1. Validate required fields
    if not email or not password:
        return False, "Invalid email or password.", None

    # 2. Normalize email
    email = str(email).strip().lower()

    if not email:
        return False, "Invalid email or password.", None

    try:
        # 3. Find user in users collection
        user = users_collection.find_one({"email": email})

        # 4. Verify user exists and password matches
        if not user or not check_password_hash(user.get("password_hash", ""), password):
            return False, "Invalid email or password.", None

        role = user.get("role")
        user_status = user.get("status")

        # 5. Role-specific validation
        if role == "Buyer":
            if user_status != "Active":
                return False, "Your account is not active.", None

        elif role == "Agent":
            agent = agents_collection.find_one({"user_id": user["_id"]})
            if not agent:
                return False, "Agent profile not found.", None

            approval_status = agent.get("approval_status")

            if approval_status == "Pending" or user_status == "Pending":
                return False, "Your agent account is pending approval.", None

            if approval_status == "Rejected" or user_status == "Rejected":
                return False, "Your agent account application was rejected.", None

            if user_status != "Active" or approval_status != "Approved":
                return False, "Your agent account is not active.", None

        elif role == "Admin":
            if user_status != "Active":
                return False, "Your admin account is not active.", None

        else:
            return False, "Invalid user role.", None

        # 6. Return safe user dictionary
        user_data = {
            "id": str(user["_id"]),
            "name": user.get("name"),
            "email": user.get("email"),
            "role": role
        }

        return True, "Login successful!", user_data

    except Exception as error:
        print("Login Error:", error)
        return False, "Login failed. Please try again.", None

