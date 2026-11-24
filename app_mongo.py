import math
import os
from functools import wraps
from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session,
    jsonify,
    Response,
    abort,
)
from dotenv import load_dotenv
from bson import ObjectId
from bson.errors import InvalidId

from database import db
from auth import login_user, register_user
from admin import get_pending_agents, update_agent_approval
from properties import (
    add_property_listing,
    get_agent_properties,
    search_properties,
    view_property_details,
    update_listing_price as prop_update_listing_price,
    remove_sold_property,
)
from inquiries import (
    create_inquiry,
    get_inquiries,
    update_inquiry_status,
)
from property_images import (
    upload_property_image,
    get_image_file,
    delete_property_image,
)

# Load environment variables
load_dotenv()

# Create Flask application
app = Flask(__name__)

# Set secret key
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY")

if not app.config["SECRET_KEY"]:
    raise ValueError("SECRET_KEY is missing from .env file")


# --------------------------------------------------
# DECORATORS FOR ACCESS CONTROL
# --------------------------------------------------

def login_required(route_function):
    @wraps(route_function)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to access this page.", "error")
            return redirect(url_for("login"))
        return route_function(*args, **kwargs)
    return wrapper


def role_required(*allowed_roles):
    """For website (HTML) routes: redirect on auth failure."""
    def decorator(route_function):
        @wraps(route_function)
        def wrapper(*args, **kwargs):
            if "user_id" not in session:
                flash("Please log in to access this page.", "error")
                return redirect(url_for("login"))

            if session.get("role") not in allowed_roles:
                flash("Access denied. Unauthorized role.", "error")
                return redirect(url_for("home"))

            return route_function(*args, **kwargs)
        return wrapper
    return decorator


def api_role_required(*allowed_roles):
    """For JSON API routes: return 401/403 JSON on auth failure."""
    def decorator(route_function):
        @wraps(route_function)
        def wrapper(*args, **kwargs):
            if "user_id" not in session:
                return jsonify({
                    "success": False,
                    "message": "Authentication required. Please log in."
                }), 401

            if session.get("role") not in allowed_roles:
                return jsonify({
                    "success": False,
                    "message": "Access denied. Insufficient permissions."
                }), 403

            return route_function(*args, **kwargs)
        return wrapper
    return decorator


# --------------------------------------------------
# CORE ROUTES
# --------------------------------------------------

# Home route
@app.route("/")
def home():
    return render_template("index.html")


# Property details route
@app.route("/property/<property_id>", methods=["GET"])
def property_details(property_id):
    """
    Renders property details HTML page for any MongoDB 24-character ObjectId string.
    Page JavaScript fetches live data via GET /api/properties/<property_id>.
    """
    return render_template("property_details.html", property_id=property_id)


# Add property page route
@app.route("/add-property", methods=["GET"])
@login_required
@role_required("Agent")
def add_property():
    return render_template("add_property.html")


# Update property price page route
@app.route("/update-property", methods=["GET"])
@login_required
@role_required("Agent")
def update_listing_price():
    return render_template("update_property.html")


# Agent inquiries dashboard page route
@app.route("/agent/inquiries", methods=["GET"])
@login_required
@role_required("Agent")
def agent_inquiries():
    """
    Renders the Agent Inquiry Dashboard.
    Restricted to authenticated users with the 'Agent' role.
    """
    return render_template("agent_inquiries.html")


# Admin dashboard page route
@app.route("/admin/dashboard", methods=["GET"])
@login_required
@role_required("Admin")
def admin_dashboard():
    """
    Renders the Admin Dashboard.
    Restricted to authenticated users with the 'Admin' role.
    """
    return render_template("admin_dashboard.html")


# Database test route
@app.route("/db-check")
def db_check():
    try:
        db.command("ping")
        return "MongoDB Connection Successful!"

    except Exception as error:
        return f"Database Connection Failed: {error}"


# --------------------------------------------------
# AUTHENTICATION ROUTES
# --------------------------------------------------

# Login route
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        success, message, user_data = login_user(email, password)

        if success and user_data:
            # Prevent session fixation
            session.clear()

            # Store only verified, non-sensitive identifiers
            session["user_id"] = user_data["id"]
            session["role"] = user_data["role"]
            session["name"] = user_data["name"]

            flash(message, "success")
            return redirect(url_for("home"))

        flash(message, "error")
        return redirect(url_for("login"))

    # GET request: redirect if already authenticated
    if "user_id" in session:
        return redirect(url_for("home"))

    return render_template("login.html")


# Logout route
@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))


# Register page route
@app.route("/register", methods=["GET"])
def register():
    if "user_id" in session:
        return redirect(url_for("home"))
    return render_template("register.html")


# --------------------------------------------------
# AUTHENTICATION API ROUTES (JSON)
# --------------------------------------------------

# User Registration API
@app.route("/api/register", methods=["POST"])
def api_register():
    if not request.is_json:
        return jsonify({
            "success": False,
            "message": "Request must be JSON."
        }), 400

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({
            "success": False,
            "message": "Invalid JSON payload."
        }), 400

    name = data.get("name")
    email = data.get("email")
    password = data.get("password")
    role = data.get("role")
    phone = data.get("phone", "")
    agency_name = data.get("agency_name", "")

    if not name or not email or not password or not role:
        return jsonify({
            "success": False,
            "message": "All required fields must be filled."
        }), 400

    if not isinstance(name, str) or not isinstance(email, str) or not isinstance(password, str) or not isinstance(role, str):
        return jsonify({
            "success": False,
            "message": "Invalid field format."
        }), 400

    success, message = register_user(
        name=name,
        email=email,
        password=password,
        role=role,
        phone=str(phone or ""),
        agency_name=str(agency_name or "")
    )

    if success:
        return jsonify({
            "success": True,
            "message": message
        }), 201

    return jsonify({
        "success": False,
        "message": message
    }), 400


# User Login API
@app.route("/api/login", methods=["POST"])
def api_login():
    if not request.is_json:
        return jsonify({
            "success": False,
            "message": "Request must be JSON."
        }), 400

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({
            "success": False,
            "message": "Invalid JSON payload."
        }), 400

    email = data.get("email")
    password = data.get("password")

    if not email or not password:
        return jsonify({
            "success": False,
            "message": "Email and password are required."
        }), 400

    if not isinstance(email, str) or not isinstance(password, str):
        return jsonify({
            "success": False,
            "message": "Invalid field format."
        }), 400

    success, message, user_data = login_user(email.strip(), password)

    if success and user_data:
        # Prevent session fixation - clear previous session
        session.clear()

        # Store only verified, non-sensitive identifiers
        session["user_id"] = user_data["id"]
        session["role"] = user_data["role"]
        session["name"] = user_data["name"]

        return jsonify({
            "success": True,
            "message": message,
            "user": user_data
        }), 200

    return jsonify({
        "success": False,
        "message": message
    }), 401


# Current Authenticated User API
@app.route("/api/auth/me", methods=["GET"])
def api_auth_me():
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({
            "authenticated": False,
            "user": None
        }), 200

    try:
        user_oid = ObjectId(user_id)
    except Exception:
        session.clear()
        return jsonify({
            "authenticated": False,
            "user": None,
            "message": "Invalid session identifier."
        }), 200

    user = db["users"].find_one({"_id": user_oid})
    if not user or user.get("status") != "Active":
        session.clear()
        return jsonify({
            "authenticated": False,
            "user": None,
            "message": "Account is inactive or not found."
        }), 200

    role = user.get("role")
    agent_info = None

    if role == "Agent":
        agent = db["agents"].find_one({"user_id": user_oid})
        if not agent or agent.get("approval_status") != "Approved":
            session.clear()
            return jsonify({
                "authenticated": False,
                "user": None,
                "message": "Agent account is not approved or profile not found."
            }), 200

        agent_info = {
            "agency_name": agent.get("agency_name", ""),
            "phone": agent.get("phone", ""),
            "approval_status": agent.get("approval_status")
        }

    user_payload = {
        "id": str(user["_id"]),
        "name": user.get("name"),
        "email": user.get("email"),
        "role": role,
        "status": user.get("status")
    }

    if agent_info:
        user_payload["agent_profile"] = agent_info

    return jsonify({
        "authenticated": True,
        "user": user_payload
    }), 200


# User Logout API
@app.route("/api/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify({
        "success": True,
        "message": "Logged out successfully."
    }), 200


# --------------------------------------------------
# ADMIN APPROVAL API ROUTES
# --------------------------------------------------

# Get all pending agents
@app.route("/api/admin/pending-agents", methods=["GET"])
@api_role_required("Admin")
def api_pending_agents():
    pending_agents = get_pending_agents()
    return jsonify({
        "success": True,
        "count": len(pending_agents),
        "agents": pending_agents
    }), 200


# Approve agent
@app.route("/api/admin/agents/<agent_id>/approve", methods=["POST"])
@api_role_required("Admin")
def api_approve_agent(agent_id):
    success, message = update_agent_approval(agent_id, "Approved")
    status_code = 200 if success else 400
    return jsonify({
        "success": success,
        "message": message
    }), status_code


# Reject agent
@app.route("/api/admin/agents/<agent_id>/reject", methods=["POST"])
@api_role_required("Admin")
def api_reject_agent(agent_id):
    success, message = update_agent_approval(agent_id, "Rejected")
    status_code = 200 if success else 400
    return jsonify({
        "success": success,
        "message": message
    }), status_code


# --------------------------------------------------
# AGENT PROPERTY API ROUTES
# --------------------------------------------------

_ADD_PROPERTY_SERVER_ERRORS = {
    "Database error occurred while creating property listing.",
    "An unexpected error occurred while creating property listing.",
}

# Add property listing
@app.route("/api/agent/properties", methods=["POST"])
@api_role_required("Agent")
def api_add_property():
    property_data = request.get_json(silent=True)
    if not isinstance(property_data, dict):
        return jsonify({
            "success": False,
            "message": "Request body must be a valid JSON object."
        }), 400

    user_id = session.get("user_id")
    # Validate that user_id is a 24-character hex string before ObjectId conversion
    if not isinstance(user_id, str) or len(user_id) != 24 or not all(
        c in "0123456789abcdefABCDEF" for c in user_id
    ):
        return jsonify({
            "success": False,
            "message": "Invalid user session."
        }), 400

    try:
        user_oid = ObjectId(user_id)
    except (InvalidId, TypeError):
        return jsonify({
            "success": False,
            "message": "Invalid user session."
        }), 400

    try:
        agent = db["agents"].find_one({"user_id": user_oid})
    except Exception as error:
        app.logger.error("Database error during agent profile lookup: %s", error)
        return jsonify({
            "success": False,
            "message": "Failed to retrieve agent profile due to a database error."
        }), 500

    if not agent:
        return jsonify({
            "success": False,
            "message": "Agent profile not found."
        }), 404

    # Do not accept agent_id from the client request
    property_data.pop("agent_id", None)

    # Derive agent_id from the authenticated Agent document
    agent_id = agent["_id"]

    try:
        success, message, property_id = add_property_listing(property_data, agent_id)
    except Exception as error:
        app.logger.error("Unexpected error in add_property_listing: %s", error)
        return jsonify({
            "success": False,
            "message": "An unexpected error occurred while creating property listing."
        }), 500

    if success:
        return jsonify({
            "success": True,
            "message": message,
            "property_id": property_id
        }), 201

    if message in _ADD_PROPERTY_SERVER_ERRORS or (isinstance(message, str) and (
        "database error" in message.lower() or "unexpected error" in message.lower()
    )):
        return jsonify({
            "success": False,
            "message": message
        }), 500

    return jsonify({
        "success": False,
        "message": message
    }), 400


# Get logged-in Agent's property listings
@app.route("/api/agent/properties", methods=["GET"])
@api_role_required("Agent")
def api_get_agent_properties():
    """
    Fetch all property listings belonging to the authenticated Agent.
    Resolves agent_id securely from the active session.
    """
    user_id = session.get("user_id")
    if not isinstance(user_id, str) or len(user_id) != 24 or not all(
        c in "0123456789abcdefABCDEF" for c in user_id
    ):
        return jsonify({
            "success": False,
            "message": "Invalid user session."
        }), 400

    try:
        user_oid = ObjectId(user_id)
    except (InvalidId, TypeError):
        return jsonify({
            "success": False,
            "message": "Invalid user session."
        }), 400

    try:
        agent = db["agents"].find_one({"user_id": user_oid})
    except Exception as error:
        app.logger.error("Database error during agent profile lookup: %s", error)
        return jsonify({
            "success": False,
            "message": "Failed to retrieve agent profile due to a database error."
        }), 500

    if not agent:
        return jsonify({
            "success": False,
            "message": "Agent profile not found."
        }), 404

    if agent.get("approval_status") != "Approved":
        return jsonify({
            "success": False,
            "message": "Access denied. Agent account is not approved."
        }), 403

    agent_id = agent["_id"]

    try:
        success, properties = get_agent_properties(agent_id)
    except Exception as error:
        app.logger.error("Unexpected error in get_agent_properties: %s", error)
        return jsonify({
            "success": False,
            "message": "An unexpected error occurred while fetching agent properties."
        }), 500

    if not success:
        return jsonify({
            "success": False,
            "message": properties if isinstance(properties, str) else "Failed to retrieve properties."
        }), 500

    safe_properties = _to_json_safe(properties)
    return jsonify({
        "success": True,
        "count": len(safe_properties),
        "properties": safe_properties
    }), 200


# --------------------------------------------------
# PUBLIC PROPERTY API ROUTES
# --------------------------------------------------

_ALLOWED_LISTING_TYPES = {"Sale", "Rent"}


def _to_json_safe(val):
    """Recursively convert BSON and date types to JSON-serializable types."""
    if isinstance(val, dict):
        return {k: _to_json_safe(v) for k, v in val.items()}
    if isinstance(val, list):
        return [_to_json_safe(item) for item in val]
    if isinstance(val, ObjectId):
        return str(val)
    if hasattr(val, "isoformat"):
        return val.isoformat()
    return val


@app.route("/api/properties", methods=["GET"])
def api_search_properties():
    """
    Public Property Search API endpoint.
    Accepts optional query parameters:
      - minimum_budget (positive number)
      - maximum_budget (positive number, >= minimum_budget)
      - rooms (integer >= 1)
      - city (non-empty string)
      - listing_type ('Sale' or 'Rent')
    """
    filters = {}

    # minimum_budget
    if "minimum_budget" in request.args:
        raw_min = request.args.get("minimum_budget")
        try:
            val = float(raw_min)
            if not math.isfinite(val) or val <= 0:
                return jsonify({
                    "success": False,
                    "message": "Invalid minimum_budget. Must be a positive number."
                }), 400
            filters["minimum_budget"] = val
        except (ValueError, TypeError):
            return jsonify({
                "success": False,
                "message": "Invalid minimum_budget. Must be a valid positive number."
            }), 400

    # maximum_budget
    if "maximum_budget" in request.args:
        raw_max = request.args.get("maximum_budget")
        try:
            val = float(raw_max)
            if not math.isfinite(val) or val <= 0:
                return jsonify({
                    "success": False,
                    "message": "Invalid maximum_budget. Must be a positive number."
                }), 400
            filters["maximum_budget"] = val
        except (ValueError, TypeError):
            return jsonify({
                "success": False,
                "message": "Invalid maximum_budget. Must be a valid positive number."
            }), 400

    # budget range check
    if "minimum_budget" in filters and "maximum_budget" in filters:
        if filters["minimum_budget"] > filters["maximum_budget"]:
            return jsonify({
                "success": False,
                "message": "minimum_budget cannot exceed maximum_budget."
            }), 400

    # rooms
    if "rooms" in request.args:
        raw_rooms = request.args.get("rooms")
        try:
            rooms_float = float(raw_rooms)
            if not math.isfinite(rooms_float):
                return jsonify({
                    "success": False,
                    "message": "Invalid rooms count. Must be an integer greater than or equal to 1."
                }), 400
            rooms_int = int(rooms_float)
            if rooms_float != rooms_int or rooms_int < 1:
                return jsonify({
                    "success": False,
                    "message": "Invalid rooms count. Must be an integer greater than or equal to 1."
                }), 400
            filters["rooms"] = rooms_int
        except (ValueError, TypeError, OverflowError):
            return jsonify({
                "success": False,
                "message": "Invalid rooms count. Must be a valid integer."
            }), 400

    # city
    if "city" in request.args:
        raw_city = request.args.get("city")
        if not isinstance(raw_city, str) or not raw_city.strip():
            return jsonify({
                "success": False,
                "message": "Invalid city. Must be a non-empty string."
            }), 400
        filters["city"] = raw_city.strip()

    # listing_type
    if "listing_type" in request.args:
        raw_type = request.args.get("listing_type")
        if raw_type not in _ALLOWED_LISTING_TYPES:
            return jsonify({
                "success": False,
                "message": "Invalid listing_type. Must be 'Sale' or 'Rent'."
            }), 400
        filters["listing_type"] = raw_type

    # Call search_properties
    try:
        success, properties = search_properties(filters)
    except Exception as error:
        app.logger.error("Unexpected error in search_properties: %s", error)
        return jsonify({
            "success": False,
            "message": "An unexpected error occurred while searching properties."
        }), 500

    if not success:
        return jsonify({
            "success": False,
            "message": "Failed to retrieve properties due to a database error."
        }), 500

    safe_properties = _to_json_safe(properties)
    return jsonify({
        "success": True,
        "count": len(safe_properties),
        "properties": safe_properties
    }), 200


# View property details
@app.route("/api/properties/<property_id>", methods=["GET"])
def api_get_property_details(property_id):
    """
    Public Property Details API endpoint.
    Retrieves full details for a single property listing by its ID.
    """
    try:
        success, property_details = view_property_details(property_id)
    except Exception as error:
        app.logger.error("Database error in view_property_details: %s", error)
        return jsonify({
            "success": False,
            "message": "Failed to retrieve property details due to a database error."
        }), 500

    if not success:
        if property_details in ("database_error", "unexpected_error"):
            return jsonify({
                "success": False,
                "message": "Failed to retrieve property details due to a database error."
            }), 500
        return jsonify({
            "success": False,
            "message": "Property not found."
        }), 404

    safe_property = _to_json_safe(property_details)
    return jsonify({
        "success": True,
        "property": safe_property
    }), 200


# Update property listing (price and/or status to Under Contract)
@app.route("/api/properties/<property_id>", methods=["PATCH"])
@api_role_required("Agent", "Admin")
def api_update_property(property_id):
    """
    Update property listing price and/or change status to 'Under Contract'.
    Accessible by authenticated Agents (own listings only) and Admins.
    """
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({
            "success": False,
            "message": "Request body must be a valid JSON object."
        }), 400

    actor_role = session.get("role")
    agent_id = None

    if actor_role == "Agent":
        user_id = session.get("user_id")
        if not isinstance(user_id, str) or len(user_id) != 24 or not all(
            c in "0123456789abcdefABCDEF" for c in user_id
        ):
            return jsonify({
                "success": False,
                "message": "Invalid user session."
            }), 400

        try:
            user_oid = ObjectId(user_id)
        except (InvalidId, TypeError):
            return jsonify({
                "success": False,
                "message": "Invalid user session."
            }), 400

        try:
            agent = db["agents"].find_one({"user_id": user_oid})
        except Exception as error:
            app.logger.error("Database error during agent profile lookup: %s", error)
            return jsonify({
                "success": False,
                "message": "Failed to retrieve agent profile due to a database error."
            }), 500

        if not agent:
            return jsonify({
                "success": False,
                "message": "Agent profile not found."
            }), 404

        if agent.get("approval_status") != "Approved":
            return jsonify({
                "success": False,
                "message": "Access denied. Agent account is not approved."
            }), 403

        agent_id = agent["_id"]

    # Ignore client-supplied agent_id
    body.pop("agent_id", None)

    new_price = body.get("new_price")
    new_status = body.get("new_status")

    try:
        success, message = prop_update_listing_price(
            property_id=property_id,
            actor_role=actor_role,
            agent_id=agent_id,
            new_price=new_price,
            new_status=new_status,
        )
    except Exception as error:
        app.logger.error("Unexpected error in update_listing_price: %s", error)
        return jsonify({
            "success": False,
            "message": "An unexpected error occurred while updating the property listing."
        }), 500

    if success:
        return jsonify({
            "success": True,
            "message": message
        }), 200

    # Map failure message to appropriate HTTP status code
    if "not authorized" in message.lower():
        return jsonify({
            "success": False,
            "message": message
        }), 403

    if "not found" in message.lower() or "could not be matched" in message.lower():
        return jsonify({
            "success": False,
            "message": message
        }), 404

    if "database error" in message.lower() or "unexpected error" in message.lower():
        return jsonify({
            "success": False,
            "message": message
        }), 500

    return jsonify({
        "success": False,
        "message": message
    }), 400


# Mark property as Sold
@app.route("/api/properties/<property_id>/sold", methods=["PATCH"])
@api_role_required("Agent", "Admin")
def api_mark_property_sold(property_id):
    """
    Mark a property listing as Sold without deleting the document.
    Accessible by authenticated Agents (own listings only) and Admins.
    """
    actor_role = session.get("role")
    agent_id = None

    if actor_role == "Agent":
        user_id = session.get("user_id")
        if not isinstance(user_id, str) or len(user_id) != 24 or not all(
            c in "0123456789abcdefABCDEF" for c in user_id
        ):
            return jsonify({
                "success": False,
                "message": "Invalid user session."
            }), 400

        try:
            user_oid = ObjectId(user_id)
        except (InvalidId, TypeError):
            return jsonify({
                "success": False,
                "message": "Invalid user session."
            }), 400

        try:
            agent = db["agents"].find_one({"user_id": user_oid})
        except Exception as error:
            app.logger.error("Database error during agent profile lookup: %s", error)
            return jsonify({
                "success": False,
                "message": "Failed to retrieve agent profile due to a database error."
            }), 500

        if not agent:
            return jsonify({
                "success": False,
                "message": "Agent profile not found."
            }), 404

        if agent.get("approval_status") != "Approved":
            return jsonify({
                "success": False,
                "message": "Access denied. Agent account is not approved."
            }), 403

        agent_id = agent["_id"]

    try:
        success, message = remove_sold_property(
            property_id=property_id,
            actor_role=actor_role,
            agent_id=agent_id,
        )
    except Exception as error:
        app.logger.error("Unexpected error in remove_sold_property: %s", error)
        return jsonify({
            "success": False,
            "message": "An unexpected error occurred while marking the property as Sold."
        }), 500

    if success:
        return jsonify({
            "success": True,
            "message": message
        }), 200

    # Map failure message to appropriate HTTP status code
    if "not authorized" in message.lower():
        return jsonify({
            "success": False,
            "message": message
        }), 403

    if "not found" in message.lower() or "could not be matched" in message.lower():
        return jsonify({
            "success": False,
            "message": message
        }), 404

    if "database error" in message.lower() or "unexpected error" in message.lower():
        return jsonify({
            "success": False,
            "message": message
        }), 500

    return jsonify({
        "success": False,
        "message": message
    }), 400


# --------------------------------------------------
# PROPERTY IMAGE API ROUTES (GRIDFS)
# --------------------------------------------------

# 1. Upload property image(s)
@app.route("/api/properties/<property_id>/images", methods=["POST"])
@api_role_required("Agent", "Admin")
def api_upload_property_images(property_id):
    """
    Property Image Upload endpoint.
    Accepts multipart/form-data with one or more files in the 'images' field.
    Accessible by authenticated Agents (own listings only) and Admins.
    """
    if not isinstance(property_id, str) or len(property_id) != 24 or not all(
        c in "0123456789abcdefABCDEF" for c in property_id
    ):
        return jsonify({
            "success": False,
            "message": "Invalid property ID format."
        }), 400

    actor_role = session.get("role")
    user_id = session.get("user_id")
    if not isinstance(user_id, str) or len(user_id) != 24 or not all(
        c in "0123456789abcdefABCDEF" for c in user_id
    ):
        return jsonify({
            "success": False,
            "message": "Invalid user session."
        }), 400

    try:
        user_oid = ObjectId(user_id)
    except (InvalidId, TypeError):
        return jsonify({
            "success": False,
            "message": "Invalid user session."
        }), 400

    try:
        user_doc = db["users"].find_one({"_id": user_oid})
    except Exception as error:
        app.logger.error("Database error during user verification: %s", error)
        return jsonify({
            "success": False,
            "message": "Failed to verify user account due to a database error."
        }), 500

    if not user_doc:
        return jsonify({
            "success": False,
            "message": "User account not found."
        }), 404

    if user_doc.get("status") != "Active":
        return jsonify({
            "success": False,
            "message": "Access denied. Account is not active."
        }), 403

    agent_id = None
    is_admin = False

    if actor_role == "Agent":
        if user_doc.get("role") != "Agent":
            return jsonify({
                "success": False,
                "message": "Access denied. Insufficient permissions."
            }), 403

        try:
            agent = db["agents"].find_one({"user_id": user_oid})
        except Exception as error:
            app.logger.error("Database error during agent profile lookup: %s", error)
            return jsonify({
                "success": False,
                "message": "Failed to retrieve agent profile due to a database error."
            }), 500

        if not agent:
            return jsonify({
                "success": False,
                "message": "Agent profile not found."
            }), 404

        if agent.get("approval_status") != "Approved":
            return jsonify({
                "success": False,
                "message": "Access denied. Agent account is not approved."
            }), 403

        agent_id = agent["_id"]
        is_admin = False

    elif actor_role == "Admin":
        if user_doc.get("role") != "Admin":
            return jsonify({
                "success": False,
                "message": "Access denied. Insufficient permissions."
            }), 403
        is_admin = True
        agent_id = None
    else:
        return jsonify({
            "success": False,
            "message": "Access denied. Insufficient permissions."
        }), 403

    # Extract files from multipart request
    if "images" not in request.files and "image" not in request.files and "file" not in request.files:
        return jsonify({
            "success": False,
            "message": "No image files provided. Please attach files under the 'images' field."
        }), 400

    files = request.files.getlist("images")
    if not files:
        files = request.files.getlist("image") or request.files.getlist("file")

    valid_files = [f for f in files if getattr(f, "filename", None) and f.filename.strip()]
    if not valid_files:
        return jsonify({
            "success": False,
            "message": "No valid image files provided."
        }), 400

    if len(valid_files) > 5:
        return jsonify({
            "success": False,
            "message": "Maximum 5 images can be uploaded per property."
        }), 400

    uploaded_records = []
    for file_obj in valid_files:
        try:
            success, message, img_data = upload_property_image(
                property_id=property_id,
                agent_id=agent_id,
                file=file_obj,
                is_admin=is_admin,
            )
        except Exception as error:
            app.logger.error("Unexpected error in upload_property_image: %s", error)
            return jsonify({
                "success": False,
                "message": "An unexpected error occurred while uploading image."
            }), 500

        if not success:
            if "not authorized" in message.lower():
                return jsonify({"success": False, "message": message}), 403
            if "not found" in message.lower():
                return jsonify({"success": False, "message": message}), 404
            if "database error" in message.lower() or "unexpected error" in message.lower():
                return jsonify({"success": False, "message": message}), 500
            return jsonify({"success": False, "message": message}), 400

        uploaded_records.append(img_data)

    return jsonify({
        "success": True,
        "message": f"Successfully uploaded {len(uploaded_records)} image{'s' if len(uploaded_records) != 1 else ''}.",
        "images": _to_json_safe(uploaded_records),
    }), 201


# 2. Retrieve property image (Public)
@app.route("/api/images/<file_id>", methods=["GET"])
def api_get_property_image(file_id):
    """
    Public Image Retrieval endpoint.
    Streams an image binary from GridFS if referenced by a property listing.
    """
    if not isinstance(file_id, str) or len(file_id) != 24 or not all(
        c in "0123456789abcdefABCDEF" for c in file_id
    ):
        return jsonify({
            "success": False,
            "message": "Invalid image file ID format."
        }), 400

    try:
        success, stream_or_msg, content_type = get_image_file(file_id)
    except Exception as error:
        app.logger.error("Unexpected error in get_image_file: %s", error)
        return jsonify({
            "success": False,
            "message": "Failed to retrieve image due to an internal error."
        }), 500

    if not success:
        if "invalid" in stream_or_msg.lower():
            return jsonify({
                "success": False,
                "message": stream_or_msg
            }), 400
        if "not found" in stream_or_msg.lower():
            return jsonify({
                "success": False,
                "message": "Image not found."
            }), 404
        if "database error" in stream_or_msg.lower() or "unexpected error" in stream_or_msg.lower():
            return jsonify({
                "success": False,
                "message": "Failed to retrieve image due to a database error."
            }), 500
        return jsonify({
            "success": False,
            "message": stream_or_msg
        }), 400

    data = stream_or_msg.read() if hasattr(stream_or_msg, "read") else stream_or_msg
    response = Response(data, mimetype=content_type)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "public, max-age=86400"
    return response


# 3. Delete property image
@app.route("/api/properties/<property_id>/images/<file_id>", methods=["DELETE"])
@api_role_required("Agent", "Admin")
def api_delete_property_image(property_id, file_id):
    """
    Delete Property Image endpoint.
    Deletes an image from GridFS and removes its reference from the property.
    Accessible by authenticated Agents (own listings only) and Admins.
    """
    if not isinstance(property_id, str) or len(property_id) != 24 or not all(
        c in "0123456789abcdefABCDEF" for c in property_id
    ):
        return jsonify({
            "success": False,
            "message": "Invalid property ID format."
        }), 400

    if not isinstance(file_id, str) or len(file_id) != 24 or not all(
        c in "0123456789abcdefABCDEF" for c in file_id
    ):
        return jsonify({
            "success": False,
            "message": "Invalid image file ID format."
        }), 400

    actor_role = session.get("role")
    user_id = session.get("user_id")
    if not isinstance(user_id, str) or len(user_id) != 24 or not all(
        c in "0123456789abcdefABCDEF" for c in user_id
    ):
        return jsonify({
            "success": False,
            "message": "Invalid user session."
        }), 400

    try:
        user_oid = ObjectId(user_id)
    except (InvalidId, TypeError):
        return jsonify({
            "success": False,
            "message": "Invalid user session."
        }), 400

    try:
        user_doc = db["users"].find_one({"_id": user_oid})
    except Exception as error:
        app.logger.error("Database error during user verification: %s", error)
        return jsonify({
            "success": False,
            "message": "Failed to verify user account due to a database error."
        }), 500

    if not user_doc:
        return jsonify({
            "success": False,
            "message": "User account not found."
        }), 404

    if user_doc.get("status") != "Active":
        return jsonify({
            "success": False,
            "message": "Access denied. Account is not active."
        }), 403

    agent_id = None
    is_admin = False

    if actor_role == "Agent":
        if user_doc.get("role") != "Agent":
            return jsonify({
                "success": False,
                "message": "Access denied. Insufficient permissions."
            }), 403

        try:
            agent = db["agents"].find_one({"user_id": user_oid})
        except Exception as error:
            app.logger.error("Database error during agent profile lookup: %s", error)
            return jsonify({
                "success": False,
                "message": "Failed to retrieve agent profile due to a database error."
            }), 500

        if not agent:
            return jsonify({
                "success": False,
                "message": "Agent profile not found."
            }), 404

        if agent.get("approval_status") != "Approved":
            return jsonify({
                "success": False,
                "message": "Access denied. Agent account is not approved."
            }), 403

        agent_id = agent["_id"]
        is_admin = False

    elif actor_role == "Admin":
        if user_doc.get("role") != "Admin":
            return jsonify({
                "success": False,
                "message": "Access denied. Insufficient permissions."
            }), 403
        is_admin = True
        agent_id = None
    else:
        return jsonify({
            "success": False,
            "message": "Access denied. Insufficient permissions."
        }), 403

    try:
        success, message = delete_property_image(
            property_id=property_id,
            file_id=file_id,
            agent_id=agent_id,
            is_admin=is_admin,
        )
    except Exception as error:
        app.logger.error("Unexpected error in delete_property_image: %s", error)
        return jsonify({
            "success": False,
            "message": "An unexpected error occurred while deleting the image."
        }), 500

    if success:
        return jsonify({
            "success": True,
            "message": message
        }), 200

    if "not authorized" in message.lower():
        return jsonify({"success": False, "message": message}), 403
    if "not found" in message.lower():
        return jsonify({"success": False, "message": message}), 404
    if "database error" in message.lower() or "unexpected error" in message.lower():
        return jsonify({"success": False, "message": message}), 500

    return jsonify({"success": False, "message": message}), 400


# --------------------------------------------------
# INQUIRY API ROUTES
# --------------------------------------------------

# 1. Submit property inquiry
@app.route("/api/inquiries", methods=["POST"])
@api_role_required("Buyer")
def api_create_inquiry():
    """
    Buyer Inquiry Submission endpoint.
    Only authenticated Buyers with an Active account can submit inquiries.
    """
    user_id = session.get("user_id")
    if not isinstance(user_id, str) or len(user_id) != 24 or not all(
        c in "0123456789abcdefABCDEF" for c in user_id
    ):
        return jsonify({
            "success": False,
            "message": "Invalid user session."
        }), 400

    try:
        user_oid = ObjectId(user_id)
    except (InvalidId, TypeError):
        return jsonify({
            "success": False,
            "message": "Invalid user session."
        }), 400

    # Verify Buyer account in MongoDB (role Buyer and Active status)
    try:
        buyer_user = db["users"].find_one({"_id": user_oid})
    except Exception as error:
        app.logger.error("Database error during buyer account verification: %s", error)
        return jsonify({
            "success": False,
            "message": "Database error occurred while verifying user account."
        }), 500

    if not buyer_user:
        return jsonify({
            "success": False,
            "message": "Buyer account not found."
        }), 404

    if buyer_user.get("role") != "Buyer":
        return jsonify({
            "success": False,
            "message": "Access denied. Insufficient permissions."
        }), 403

    if buyer_user.get("status") != "Active":
        return jsonify({
            "success": False,
            "message": "Access denied. Buyer account is not active."
        }), 403

    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({
            "success": False,
            "message": "Invalid request body. JSON object required."
        }), 400

    property_id = body.get("property_id")
    message = body.get("message")
    phone = body.get("phone")

    try:
        success, res_message, inquiry_id = create_inquiry(
            property_id=property_id,
            buyer_user_id=user_oid,
            message=message,
            phone=phone,
        )
    except Exception as error:
        app.logger.error("Unexpected error in create_inquiry: %s", error)
        return jsonify({
            "success": False,
            "message": "An unexpected error occurred while creating inquiry."
        }), 500

    if success:
        return jsonify({
            "success": True,
            "message": res_message,
            "inquiry_id": inquiry_id,
        }), 201

    if "database error" in res_message.lower() or "unexpected error" in res_message.lower():
        return jsonify({
            "success": False,
            "message": res_message
        }), 500

    if "not found" in res_message.lower():
        return jsonify({
            "success": False,
            "message": res_message
        }), 404

    return jsonify({
        "success": False,
        "message": res_message
    }), 400


# 2. Agent inquiries list
@app.route("/api/agent/inquiries", methods=["GET"])
@api_role_required("Agent")
def api_get_agent_inquiries():
    """
    Retrieve inquiries for properties listed by the authenticated Agent.
    Supports optional status and property_id query parameters.
    """
    user_id = session.get("user_id")
    if not isinstance(user_id, str) or len(user_id) != 24 or not all(
        c in "0123456789abcdefABCDEF" for c in user_id
    ):
        return jsonify({
            "success": False,
            "message": "Invalid user session."
        }), 400

    try:
        user_oid = ObjectId(user_id)
    except (InvalidId, TypeError):
        return jsonify({
            "success": False,
            "message": "Invalid user session."
        }), 400

    # Verify Agent user account and approval status in MongoDB
    try:
        user_doc = db["users"].find_one({"_id": user_oid})
        agent_doc = db["agents"].find_one({"user_id": user_oid})
    except Exception as error:
        app.logger.error("Database error during agent verification: %s", error)
        return jsonify({
            "success": False,
            "message": "Failed to retrieve agent profile due to a database error."
        }), 500

    if not user_doc or not agent_doc:
        return jsonify({
            "success": False,
            "message": "Agent profile not found."
        }), 404

    if user_doc.get("role") != "Agent":
        return jsonify({
            "success": False,
            "message": "Access denied. Insufficient permissions."
        }), 403

    if user_doc.get("status") != "Active":
        return jsonify({
            "success": False,
            "message": "Access denied. Agent account is not active."
        }), 403

    if agent_doc.get("approval_status") != "Approved":
        return jsonify({
            "success": False,
            "message": "Access denied. Agent account is not approved."
        }), 403

    status_filter = request.args.get("status")
    property_id = request.args.get("property_id")

    try:
        success, result = get_inquiries(
            actor_role="Agent",
            agent_id=agent_doc["_id"],
            status_filter=status_filter,
            property_id=property_id,
        )
    except Exception as error:
        app.logger.error("Unexpected error in get_inquiries: %s", error)
        return jsonify({
            "success": False,
            "message": "An unexpected error occurred while retrieving inquiries."
        }), 500

    if success:
        safe_inquiries = _to_json_safe(result)
        return jsonify({
            "success": True,
            "count": len(safe_inquiries),
            "inquiries": safe_inquiries,
        }), 200

    if "database error" in result.lower() or "unexpected error" in result.lower():
        return jsonify({
            "success": False,
            "message": result
        }), 500

    return jsonify({
        "success": False,
        "message": result
    }), 400


# 3. Admin inquiries list
@app.route("/api/admin/inquiries", methods=["GET"])
@api_role_required("Admin")
def api_get_admin_inquiries():
    """
    Retrieve inquiries across all listings for Admin.
    Supports optional status and property_id query parameters.
    """
    user_id = session.get("user_id")
    if not isinstance(user_id, str) or len(user_id) != 24 or not all(
        c in "0123456789abcdefABCDEF" for c in user_id
    ):
        return jsonify({
            "success": False,
            "message": "Invalid user session."
        }), 400

    try:
        user_oid = ObjectId(user_id)
    except (InvalidId, TypeError):
        return jsonify({
            "success": False,
            "message": "Invalid user session."
        }), 400

    # Verify Admin account still exists, has role Admin, and status Active in MongoDB
    try:
        admin_user = db["users"].find_one({"_id": user_oid})
    except Exception as error:
        app.logger.error("Database error during admin verification: %s", error)
        return jsonify({
            "success": False,
            "message": "Failed to retrieve user profile due to a database error."
        }), 500

    if not admin_user:
        return jsonify({
            "success": False,
            "message": "Admin account not found."
        }), 404

    if admin_user.get("role") != "Admin":
        return jsonify({
            "success": False,
            "message": "Access denied. Insufficient permissions."
        }), 403

    if admin_user.get("status") != "Active":
        return jsonify({
            "success": False,
            "message": "Access denied. Admin account is not active."
        }), 403

    status_filter = request.args.get("status")
    property_id = request.args.get("property_id")

    try:
        success, result = get_inquiries(
            actor_role="Admin",
            agent_id=None,
            status_filter=status_filter,
            property_id=property_id,
        )
    except Exception as error:
        app.logger.error("Unexpected error in get_inquiries: %s", error)
        return jsonify({
            "success": False,
            "message": "An unexpected error occurred while retrieving inquiries."
        }), 500

    if success:
        safe_inquiries = _to_json_safe(result)
        return jsonify({
            "success": True,
            "count": len(safe_inquiries),
            "inquiries": safe_inquiries,
        }), 200

    if "database error" in result.lower() or "unexpected error" in result.lower():
        return jsonify({
            "success": False,
            "message": result
        }), 500

    return jsonify({
        "success": False,
        "message": result
    }), 400


# 4. Update inquiry status
@app.route("/api/inquiries/<inquiry_id>/status", methods=["PATCH"])
@api_role_required("Agent", "Admin")
def api_update_inquiry_status(inquiry_id):
    """
    Update inquiry status to New, Contacted, or Closed.
    Accessible by authenticated Agents (own listings' inquiries only) and Admins.
    """
    actor_role = session.get("role")
    agent_id = None

    user_id = session.get("user_id")
    if not isinstance(user_id, str) or len(user_id) != 24 or not all(
        c in "0123456789abcdefABCDEF" for c in user_id
    ):
        return jsonify({
            "success": False,
            "message": "Invalid user session."
        }), 400

    try:
        user_oid = ObjectId(user_id)
    except (InvalidId, TypeError):
        return jsonify({
            "success": False,
            "message": "Invalid user session."
        }), 400

    if actor_role == "Agent":
        try:
            user_doc = db["users"].find_one({"_id": user_oid})
            agent_doc = db["agents"].find_one({"user_id": user_oid})
        except Exception as error:
            app.logger.error("Database error during agent verification: %s", error)
            return jsonify({
                "success": False,
                "message": "Failed to retrieve agent profile due to a database error."
            }), 500

        if not user_doc or not agent_doc:
            return jsonify({
                "success": False,
                "message": "Agent profile not found."
            }), 404

        if user_doc.get("role") != "Agent":
            return jsonify({
                "success": False,
                "message": "Access denied. Insufficient permissions."
            }), 403

        if user_doc.get("status") != "Active":
            return jsonify({
                "success": False,
                "message": "Access denied. Agent account is not active."
            }), 403

        if agent_doc.get("approval_status") != "Approved":
            return jsonify({
                "success": False,
                "message": "Access denied. Agent account is not approved."
            }), 403

        agent_id = agent_doc["_id"]

    elif actor_role == "Admin":
        try:
            admin_user = db["users"].find_one({"_id": user_oid})
        except Exception as error:
            app.logger.error("Database error during admin verification: %s", error)
            return jsonify({
                "success": False,
                "message": "Failed to retrieve user profile due to a database error."
            }), 500

        if not admin_user:
            return jsonify({
                "success": False,
                "message": "Admin account not found."
            }), 404

        if admin_user.get("role") != "Admin":
            return jsonify({
                "success": False,
                "message": "Access denied. Insufficient permissions."
            }), 403

        if admin_user.get("status") != "Active":
            return jsonify({
                "success": False,
                "message": "Access denied. Admin account is not active."
            }), 403

    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({
            "success": False,
            "message": "Invalid request body. JSON object required."
        }), 400

    new_status = body.get("status")

    try:
        success, message = update_inquiry_status(
            inquiry_id=inquiry_id,
            actor_role=actor_role,
            new_status=new_status,
            agent_id=agent_id,
        )
    except Exception as error:
        app.logger.error("Unexpected error in update_inquiry_status: %s", error)
        return jsonify({
            "success": False,
            "message": "An unexpected error occurred while updating inquiry status."
        }), 500

    if success:
        return jsonify({
            "success": True,
            "message": message
        }), 200

    if "not authorized" in message.lower():
        return jsonify({
            "success": False,
            "message": message
        }), 403

    if "not found" in message.lower():
        return jsonify({
            "success": False,
            "message": message
        }), 404

    if "database error" in message.lower() or "unexpected error" in message.lower():
        return jsonify({
            "success": False,
            "message": message
        }), 500

    return jsonify({
        "success": False,
        "message": message
    }), 400


# Run application


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    debug_mode = os.environ.get("FLASK_DEBUG", "False").lower() in ("true", "1")
    app.run(host="0.0.0.0", port=port, debug=debug_mode, use_reloader=False)
