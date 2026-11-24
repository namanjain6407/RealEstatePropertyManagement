import math
from datetime import datetime, timezone
from bson import ObjectId
from bson.errors import InvalidId
from pymongo.errors import PyMongoError

from database import db, client

# MongoDB collections
properties_collection = db["properties"]
locations_collection = db["locations"]
agents_collection = db["agents"]
users_collection = db["users"]


class _TransactionError(Exception):
    """Internal exception to trigger transaction abort on validation failure."""
    pass


ALLOWED_PROPERTY_TYPES = {
    "Apartment",
    "Independent House",
    "Villa",
    "Plot",
    "Commercial",
    "PG",
    "Hostel",
}

ALLOWED_LISTING_TYPES = {"Sale", "Rent"}

ROOMS_REQUIRED_TYPES = {
    "Apartment",
    "Independent House",
    "Villa",
    "PG",
    "Hostel",
}


def add_property_listing(property_data, agent_id):
    """
    Creates a new location and property listing in a single MongoDB transaction.

    Args:
        property_data (dict): Dictionary containing property and location fields.
        agent_id (str | ObjectId): Authenticated agent's ObjectId or hex string.

    Returns:
        tuple: (success: bool, message: str, property_id: str | None)
    """
    # 1. Validate property_data structure
    if not isinstance(property_data, dict):
        return False, "Property data must be a dictionary.", None

    # 2. Validate agent_id
    if isinstance(agent_id, str):
        try:
            agent_oid = ObjectId(agent_id)
        except (InvalidId, TypeError):
            return False, "Invalid agent ID format.", None
    elif isinstance(agent_id, ObjectId):
        agent_oid = agent_id
    else:
        return False, "Invalid agent ID format.", None

    # 3. Validate property fields
    title = property_data.get("title")
    if not isinstance(title, str) or len(title.strip()) < 3:
        return False, "Title must be a string with at least 3 characters.", None
    title = title.strip()

    property_type = property_data.get("property_type")
    if property_type not in ALLOWED_PROPERTY_TYPES:
        return (
            False,
            f"Invalid property type '{property_type}'. Allowed: {', '.join(sorted(ALLOWED_PROPERTY_TYPES))}.",
            None,
        )

    listing_type = property_data.get("listing_type")
    if listing_type not in ALLOWED_LISTING_TYPES:
        return False, f"Invalid listing type '{listing_type}'. Must be 'Sale' or 'Rent'.", None

    # Validate area_sqft (> 0, finite)
    area_raw = property_data.get("area_sqft")
    if area_raw is None or isinstance(area_raw, bool):
        return False, "Area in sqft is required and must be a positive number.", None
    try:
        area_sqft = float(area_raw)
        if not math.isfinite(area_sqft) or area_sqft <= 0:
            return False, "Area in sqft must be a finite number greater than 0.", None
    except (ValueError, TypeError):
        return False, "Area in sqft must be a valid positive number.", None

    # Validate price (> 0, finite)
    price_raw = property_data.get("price")
    if price_raw is None or isinstance(price_raw, bool):
        return False, "Price is required and must be a positive number.", None
    try:
        price = float(price_raw)
        if not math.isfinite(price) or price <= 0:
            return False, "Price must be a finite number greater than 0.", None
    except (ValueError, TypeError):
        return False, "Price must be a valid positive number.", None

    # Validate description
    description = property_data.get("description")
    if not isinstance(description, str):
        return False, "Description must be a string.", None
    description = description.strip()

    # Validate rooms
    rooms_raw = property_data.get("rooms")
    rooms = None

    if property_type in ROOMS_REQUIRED_TYPES:
        if rooms_raw is None or rooms_raw == "" or isinstance(rooms_raw, bool):
            return False, f"Number of rooms is required for {property_type}.", None
        try:
            rooms_val = int(rooms_raw)
            if float(rooms_raw) != rooms_val or rooms_val < 1:
                return False, "Number of rooms must be an integer greater than or equal to 1.", None
            rooms = rooms_val
        except (ValueError, TypeError):
            return False, "Number of rooms must be a valid integer greater than or equal to 1.", None
    else:
        # Optional for Plot and Commercial
        if rooms_raw is not None and rooms_raw != "":
            if isinstance(rooms_raw, bool):
                return False, "Number of rooms must be an integer greater than or equal to 1.", None
            try:
                rooms_val = int(rooms_raw)
                if float(rooms_raw) != rooms_val or rooms_val < 1:
                    return False, "Number of rooms must be an integer greater than or equal to 1.", None
                rooms = rooms_val
            except (ValueError, TypeError):
                return False, "Number of rooms must be a valid integer greater than or equal to 1.", None

    # 4. Validate location fields (support either nested under 'location' or top-level)
    loc_data = property_data.get("location")
    if not isinstance(loc_data, dict):
        loc_data = property_data

    address = loc_data.get("address")
    if not isinstance(address, str) or len(address.strip()) < 5:
        return False, "Address must be a string with at least 5 characters.", None
    address = address.strip()

    locality = loc_data.get("locality")
    if not isinstance(locality, str) or len(locality.strip()) < 2:
        return False, "Locality must be a string with at least 2 characters.", None
    locality = locality.strip()

    city = loc_data.get("city")
    if not isinstance(city, str) or len(city.strip()) < 2:
        return False, "City must be a string with at least 2 characters.", None
    city = city.strip()

    state = loc_data.get("state")
    if not isinstance(state, str) or len(state.strip()) < 2:
        return False, "State must be a string with at least 2 characters.", None
    state = state.strip()

    # Validate pincode (strictly a string of exactly 6 numeric digits, preserving leading zeros)
    pincode_raw = loc_data.get("pincode")
    if not isinstance(pincode_raw, str):
        return False, "Pincode must be a string containing exactly 6 numeric digits.", None
    pincode = pincode_raw.strip()
    if not (len(pincode) == 6 and pincode.isdigit()):
        return False, "Pincode must be a string containing exactly 6 numeric digits.", None

    # Validate latitude and longitude (optional, but both or neither must be provided)
    lat_raw = loc_data.get("latitude")
    long_raw = loc_data.get("longitude")

    lat_is_empty = lat_raw is None or (isinstance(lat_raw, str) and not lat_raw.strip())
    long_is_empty = long_raw is None or (isinstance(long_raw, str) and not long_raw.strip())

    if lat_is_empty and long_is_empty:
        latitude = None
        longitude = None
    elif lat_is_empty or long_is_empty:
        return False, "Both latitude and longitude must be provided, or both must be omitted.", None
    else:
        if isinstance(lat_raw, bool):
            return False, "Latitude must be a valid number between -90 and 90.", None
        try:
            latitude = float(lat_raw)
            if not math.isfinite(latitude) or not (-90.0 <= latitude <= 90.0):
                return False, "Latitude must be a finite number between -90 and 90.", None
        except (ValueError, TypeError):
            return False, "Latitude must be a valid number between -90 and 90.", None

        if isinstance(long_raw, bool):
            return False, "Longitude must be a valid number between -180 and 180.", None
        try:
            longitude = float(long_raw)
            if not math.isfinite(longitude) or not (-180.0 <= longitude <= 180.0):
                return False, "Longitude must be a finite number between -180 and 180.", None
        except (ValueError, TypeError):
            return False, "Longitude must be a valid number between -180 and 180.", None

    # 5. Prepare documents with UTC timestamps and GeoJSON coordinates
    now = datetime.now(timezone.utc)

    location_doc = {
        "address": address,
        "locality": locality,
        "city": city,
        "state": state,
        "pincode": pincode,
        "latitude": latitude,
        "longitude": longitude,
        "created_at": now,
        "updated_at": now,
    }
    if latitude is not None and longitude is not None:
        location_doc["coordinates"] = {
            "type": "Point",
            "coordinates": [longitude, latitude],
        }

    property_doc = {
        "title": title,
        "property_type": property_type,
        "listing_type": listing_type,
        "area_sqft": area_sqft,
        "price": price,
        "description": description,
        "status": "Available",
        "agent_id": agent_oid,
        "location_id": None,
        "images": [],
        "created_at": now,
        "updated_at": now,
    }
    if rooms is not None:
        property_doc["rooms"] = rooms

    # 6. Execute location and property insertion in a single transaction
    try:
        with client.start_session() as session:
            with session.start_transaction():
                # Verify agent existence and approval status inside session
                agent = agents_collection.find_one({"_id": agent_oid}, session=session)
                if not agent:
                    raise _TransactionError("Agent record not found.")

                if agent.get("approval_status") != "Approved":
                    status = agent.get("approval_status")
                    raise _TransactionError(
                        f"Agent is not approved to create listings (current status: '{status}')."
                    )

                # Insert location first
                loc_result = locations_collection.insert_one(location_doc, session=session)
                property_doc["location_id"] = loc_result.inserted_id

                # Insert property
                prop_result = properties_collection.insert_one(property_doc, session=session)
                property_id = prop_result.inserted_id

        return True, "Property listing created successfully.", str(property_id)

    except _TransactionError as err:
        return False, str(err), None
    except PyMongoError as error:
        print("Database Error in add_property_listing:", error)
        return False, "Database error occurred while creating property listing.", None
    except Exception as error:
        print("Unexpected Error in add_property_listing:", error)
        return False, "An unexpected error occurred while creating property listing.", None


# Public statuses visible in search results (Sold is intentionally excluded)
_PUBLIC_STATUSES = ["Available", "Under Contract"]


def search_properties(filters=None):
    """
    Search property listings using optional filters, joining location data
    via a MongoDB aggregation $lookup.

    Visible statuses: "Available" and "Under Contract".
    "Sold" properties are never returned.

    Args:
        filters (dict | None): Optional dictionary with any of:
            - minimum_budget (numeric, > 0)
            - maximum_budget (numeric, > 0, >= minimum_budget)
            - rooms (integer, >= 1)
            - city (string)
            - listing_type ("Sale" or "Rent")

    Returns:
        tuple:
            (True,  list[dict])  on success (empty list when no results)
            (False, [])          on validation error or database error
    """
    # None is explicitly allowed and treated as "no filters applied".
    # Any other non-dict type is an invalid call and returns a failure immediately.
    if filters is None:
        filters = {}
    elif not isinstance(filters, dict):
        return False, []

    # ── Filter validation ────────────────────────────────────────────────
    match_stage = {"status": {"$in": _PUBLIC_STATUSES}}

    # minimum_budget
    min_budget_raw = filters.get("minimum_budget")
    min_budget = None
    if min_budget_raw is not None:
        if isinstance(min_budget_raw, bool):
            return False, []
        try:
            min_budget = float(min_budget_raw)
            if not math.isfinite(min_budget) or min_budget <= 0:
                return False, []
        except (ValueError, TypeError):
            return False, []

    # maximum_budget
    max_budget_raw = filters.get("maximum_budget")
    max_budget = None
    if max_budget_raw is not None:
        if isinstance(max_budget_raw, bool):
            return False, []
        try:
            max_budget = float(max_budget_raw)
            if not math.isfinite(max_budget) or max_budget <= 0:
                return False, []
        except (ValueError, TypeError):
            return False, []

    # min must not exceed max when both are present
    if min_budget is not None and max_budget is not None and min_budget > max_budget:
        return False, []

    # Build price filter
    if min_budget is not None or max_budget is not None:
        price_filter = {}
        if min_budget is not None:
            price_filter["$gte"] = min_budget
        if max_budget is not None:
            price_filter["$lte"] = max_budget
        match_stage["price"] = price_filter

    # rooms
    rooms_raw = filters.get("rooms")
    if rooms_raw is not None:
        if isinstance(rooms_raw, bool):
            return False, []
        try:
            rooms_val = int(rooms_raw)
            if float(rooms_raw) != rooms_val or rooms_val < 1:
                return False, []
            match_stage["rooms"] = rooms_val
        except (ValueError, TypeError):
            return False, []

    # listing_type
    listing_type = filters.get("listing_type")
    if listing_type is not None:
        if listing_type not in ALLOWED_LISTING_TYPES:
            return False, []
        match_stage["listing_type"] = listing_type

    # city — applied after $lookup so we match on the joined location document
    city_raw = filters.get("city")
    city_filter = None
    if city_raw is not None:
        if not isinstance(city_raw, str) or not city_raw.strip():
            return False, []
        city_filter = city_raw.strip()

    # ── Aggregation pipeline ──────────────────────────────────────────────
    pipeline = [
        # Stage 1: filter on property-level fields (status, price, rooms, listing_type)
        {"$match": match_stage},

        # Stage 2: join with locations to bring in city, locality, address
        {
            "$lookup": {
                "from": "locations",
                "localField": "location_id",
                "foreignField": "_id",
                "as": "location",
            }
        },

        # Stage 3: unwind the joined array (keep properties with no location via preserveNullAndEmptyArrays)
        {
            "$unwind": {
                "path": "$location",
                "preserveNullAndEmptyArrays": True,
            }
        },
    ]

    # Stage 4 (conditional): filter by city on the joined field
    if city_filter is not None:
        pipeline.append({
            "$match": {"location.city": {"$regex": f"^{city_filter}$", "$options": "i"}}
        })

    # Stage 5: sort newest first — BEFORE $project so created_at is still available
    pipeline.append({"$sort": {"created_at": -1}})

    # Stage 6: project only the public fields callers need; convert _id to string
    pipeline.append({
        "$project": {
            "_id": 0,
            "property_id": {"$toString": "$_id"},
            "title": 1,
            "property_type": 1,
            "listing_type": 1,
            "area_sqft": 1,
            "price": 1,
            "rooms": 1,
            "status": 1,
            "images": 1,
            "city": "$location.city",
            "locality": "$location.locality",
            "address": "$location.address",
        }
    })

    # ── Execute ───────────────────────────────────────────────────────────
    try:
        cursor = properties_collection.aggregate(pipeline)
        results = list(cursor)
        return True, results

    except PyMongoError as error:
        print("Database Error in search_properties:", error)
        return False, []
    except Exception as error:
        print("Unexpected Error in search_properties:", error)
        return False, []


def get_agent_properties(agent_id):
    """
    Fetch all property listings belonging to a specific Agent.

    Args:
        agent_id (str | ObjectId): The Agent document's _id.

    Returns:
        tuple: (True, list[dict]) on success, or (False, "error_message") on failure.
    """
    if isinstance(agent_id, str):
        if not ObjectId.is_valid(agent_id):
            return False, "Invalid agent ID format."
        try:
            agent_oid = ObjectId(agent_id)
        except (InvalidId, TypeError):
            return False, "Invalid agent ID format."
    elif isinstance(agent_id, ObjectId):
        agent_oid = agent_id
    else:
        return False, "Invalid agent ID format."

    pipeline = [
        {"$match": {"agent_id": agent_oid}},
        {
            "$lookup": {
                "from": "locations",
                "localField": "location_id",
                "foreignField": "_id",
                "as": "location",
            }
        },
        {
            "$unwind": {
                "path": "$location",
                "preserveNullAndEmptyArrays": True,
            }
        },
        {"$sort": {"created_at": -1}},
        {
            "$project": {
                "_id": 0,
                "property_id": {"$toString": "$_id"},
                "title": 1,
                "price": 1,
                "status": 1,
                "property_type": 1,
                "listing_type": 1,
                "area_sqft": 1,
                "rooms": 1,
                "images": 1,
                "created_at": 1,
                "updated_at": 1,
                "location": {
                    "city": "$location.city",
                    "locality": "$location.locality",
                    "address": "$location.address",
                    "state": "$location.state",
                    "pincode": "$location.pincode",
                },
            }
        },
    ]

    try:
        cursor = properties_collection.aggregate(pipeline)
        properties = list(cursor)
        return True, properties
    except PyMongoError as error:
        print("Database Error in get_agent_properties:", error)
        return False, "Database error occurred while fetching agent properties."
    except Exception as error:
        print("Unexpected Error in get_agent_properties:", error)
        return False, "An unexpected error occurred while fetching agent properties."


# Roles permitted to call update_listing_price()
_ALLOWED_UPDATE_ROLES = {"Agent", "Admin"}

# Statuses an Agent or Admin may set via update_listing_price()
_ALLOWED_NEW_STATUSES = {"Under Contract"}

# A property with this status can never be updated
_TERMINAL_STATUS = "Sold"


def update_listing_price(
    property_id,
    actor_role,
    agent_id=None,
    new_price=None,
    new_status=None,
):
    """
    Update the price and/or status of a property listing.

    Authorization rules:
        - actor_role must be "Agent" or "Admin".
        - An Agent may only update listings whose agent_id matches their own.
        - An Admin may update any listing regardless of agent_id.
        - agent_id is ignored (and must not be supplied) for Admin actors.

    Supported operations (at least one required):
        - new_price:  Finite positive number  → updates price field.
        - new_status: "Under Contract"        → updates status field.

    Sold properties are permanently rejected.

    Args:
        property_id  (str | ObjectId): The property's MongoDB _id.
        actor_role   (str):            "Agent" or "Admin".
        agent_id     (str | ObjectId | None): Required for Agent actors;
                                              ignored for Admin actors.
        new_price    (numeric | None): Optional new price (> 0, finite).
        new_status   (str | None):     Optional new status ("Under Contract").

    Returns:
        tuple: (True, success_message) or (False, error_message)
    """

    # 1. Validate actor_role
    if actor_role not in _ALLOWED_UPDATE_ROLES:
        return False, f"Invalid actor role '{actor_role}'. Must be 'Agent' or 'Admin'."

    # 2. Validate property_id → ObjectId
    if isinstance(property_id, str):
        try:
            prop_oid = ObjectId(property_id)
        except (InvalidId, TypeError):
            return False, "Invalid property ID format."
    elif isinstance(property_id, ObjectId):
        prop_oid = property_id
    else:
        return False, "Invalid property ID format."

    # 3. For Agent actor: validate and resolve agent_id
    agent_oid = None
    if actor_role == "Agent":
        if isinstance(agent_id, str):
            try:
                agent_oid = ObjectId(agent_id)
            except (InvalidId, TypeError):
                return False, "Invalid agent ID format."
        elif isinstance(agent_id, ObjectId):
            agent_oid = agent_id
        else:
            return False, "Invalid agent ID format."

    # 4. Validate new_price (when supplied)
    validated_price = None
    if new_price is not None:
        if isinstance(new_price, bool):
            return False, "New price must be a finite positive number."
        try:
            validated_price = float(new_price)
            if not math.isfinite(validated_price) or validated_price <= 0:
                return False, "New price must be a finite positive number."
        except (ValueError, TypeError):
            return False, "New price must be a finite positive number."

    # 5. Validate new_status (when supplied)
    if new_status is not None and new_status not in _ALLOWED_NEW_STATUSES:
        return (
            False,
            f"Invalid status '{new_status}'. Only 'Under Contract' may be set via this operation."
        )

    # 6. Require at least one operation
    if validated_price is None and new_status is None:
        return False, "At least one of new_price or new_status must be supplied."

    # 7. Build the MongoDB query filter and $set payload
    now = datetime.now(timezone.utc)

    # Base filter: property must exist and must not be Sold
    query_filter = {
        "_id": prop_oid,
        "status": {"$ne": _TERMINAL_STATUS},
    }

    # Agent ownership constraint: match only their own listing
    if actor_role == "Agent":
        query_filter["agent_id"] = agent_oid

    # Build the $set payload
    set_payload = {"updated_at": now}
    if validated_price is not None:
        set_payload["price"] = validated_price
    if new_status is not None:
        set_payload["status"] = new_status

    # 8. Execute update_one()
    try:
        result = properties_collection.update_one(
            query_filter,
            {"$set": set_payload},
        )
    except PyMongoError as error:
        print("Database Error in update_listing_price:", error)
        return False, "Database error occurred while updating the listing."
    except Exception as error:
        print("Unexpected Error in update_listing_price:", error)
        return False, "An unexpected error occurred while updating the listing."

    # 9. Interpret the result
    if result.matched_count == 0:
        # Distinguish between "property doesn't exist", "it's Sold", and "wrong agent"
        # by doing a lightweight read without ownership/status constraints.
        try:
            existing = properties_collection.find_one(
                {"_id": prop_oid},
                {"status": 1, "agent_id": 1},
            )
        except PyMongoError:
            existing = None

        if existing is None:
            return False, "Property listing not found."

        if existing.get("status") == _TERMINAL_STATUS:
            return False, "Sold properties cannot be updated."

        if actor_role == "Agent":
            return False, "You are not authorized to update this property listing."

        return False, "Property listing could not be matched for update."

    return True, "Property listing updated successfully."


def view_property_details(property_id):
    """
    Retrieve full details for a single property listing, joining location
    and approved agent contact information.

    Args:
        property_id (str | ObjectId): The property's MongoDB _id.

    Returns:
        tuple:
            (True, property_details: dict) on success.
            (False, None) if property is not found or ID is invalid.
            (False, "database_error") on PyMongoError.
            (False, "unexpected_error") on unexpected exceptions.
    """
    # 1. Validate property_id
    if isinstance(property_id, str):
        if not ObjectId.is_valid(property_id):
            return False, None
        try:
            prop_oid = ObjectId(property_id)
        except (InvalidId, TypeError):
            return False, None
    elif isinstance(property_id, ObjectId):
        prop_oid = property_id
    else:
        return False, None

    # 2. Build aggregation pipeline to join locations, agents, and users
    pipeline = [
        {"$match": {"_id": prop_oid}},
        {
            "$lookup": {
                "from": "locations",
                "localField": "location_id",
                "foreignField": "_id",
                "as": "location",
            }
        },
        {
            "$unwind": {
                "path": "$location",
                "preserveNullAndEmptyArrays": True,
            }
        },
        {
            "$lookup": {
                "from": "agents",
                "localField": "agent_id",
                "foreignField": "_id",
                "as": "agent",
            }
        },
        {
            "$unwind": {
                "path": "$agent",
                "preserveNullAndEmptyArrays": True,
            }
        },
        {
            "$lookup": {
                "from": "users",
                "localField": "agent.user_id",
                "foreignField": "_id",
                "as": "user",
            }
        },
        {
            "$unwind": {
                "path": "$user",
                "preserveNullAndEmptyArrays": True,
            }
        },
    ]

    try:
        results = list(properties_collection.aggregate(pipeline))
        if not results:
            return False, None
        doc = results[0]

        # Location details
        loc = doc.get("location")
        if isinstance(loc, dict):
            loc_details = {
                "address": loc.get("address"),
                "locality": loc.get("locality"),
                "city": loc.get("city"),
                "state": loc.get("state"),
                "pincode": loc.get("pincode"),
                "latitude": loc.get("latitude"),
                "longitude": loc.get("longitude"),
            }
        else:
            loc_details = None

        # Agent details: only exposed if approval_status == "Approved"
        agent = doc.get("agent")
        user = doc.get("user")

        if isinstance(agent, dict) and agent.get("approval_status") == "Approved":
            user_dict = user if isinstance(user, dict) else {}
            agent_details = {
                "name": user_dict.get("name"),
                "email": user_dict.get("email"),
                "phone": agent.get("phone"),
                "agency_name": agent.get("agency_name"),
            }
        else:
            agent_details = None

        # Construct safe output dictionary (never exposing password_hash or internal ObjectIds)
        property_details = {
            "property_id": str(doc["_id"]),
            "title": doc.get("title"),
            "property_type": doc.get("property_type"),
            "listing_type": doc.get("listing_type"),
            "area_sqft": doc.get("area_sqft"),
            "price": doc.get("price"),
            "description": doc.get("description"),
            "status": doc.get("status"),
            "images": doc.get("images", []),
            "location": loc_details,
            "location_details": loc_details,
            "agent": agent_details,
            "agent_details": agent_details,
        }

        # Include rooms if available
        if "rooms" in doc and doc["rooms"] is not None:
            property_details["rooms"] = doc["rooms"]

        # Flattened location fields for direct access / templates
        if loc_details:
            property_details["address"] = loc_details["address"]
            property_details["locality"] = loc_details["locality"]
            property_details["city"] = loc_details["city"]
            property_details["state"] = loc_details["state"]
            property_details["pincode"] = loc_details["pincode"]
            property_details["latitude"] = loc_details["latitude"]
            property_details["longitude"] = loc_details["longitude"]
        else:
            property_details["address"] = None
            property_details["locality"] = None
            property_details["city"] = None
            property_details["state"] = None
            property_details["pincode"] = None
            property_details["latitude"] = None
            property_details["longitude"] = None

        # Flattened agent fields for templates
        if agent_details:
            property_details["agent_name"] = agent_details["name"]
            property_details["agent_email"] = agent_details["email"]
            property_details["agent_phone"] = agent_details["phone"]
            property_details["agency_name"] = agent_details["agency_name"]
        else:
            property_details["agent_name"] = None
            property_details["agent_email"] = None
            property_details["agent_phone"] = None
            property_details["agency_name"] = None

        return True, property_details

    except PyMongoError as error:
        print("Database Error in view_property_details:", error)
        return False, "database_error"
    except Exception as error:
        print("Unexpected Error in view_property_details:", error)
        return False, "unexpected_error"


def remove_sold_property(property_id, actor_role, agent_id=None):
    """
    Mark a property listing as Sold without deleting the document.

    Authorization rules:
        - actor_role must be "Agent" or "Admin".
        - An Agent may only mark their own listing as Sold.
        - An Admin may mark any non-Sold listing as Sold.
        - agent_id is required for Agent actors and ignored for Admin actors.

    Status constraints:
        - Updates status to "Sold" and stamps updated_at with current UTC datetime.
        - Rejects properties already marked "Sold".
        - Documents are never deleted.

    Args:
        property_id (str | ObjectId): The property's MongoDB _id.
        actor_role (str): "Agent" or "Admin".
        agent_id (str | ObjectId | None): Required for Agent actors; ignored for Admin.

    Returns:
        tuple: (True, success_message) or (False, error_message)
    """
    # 1. Validate actor_role (must be string before checking membership in set)
    if not isinstance(actor_role, str) or actor_role not in _ALLOWED_UPDATE_ROLES:
        return False, f"Invalid actor role '{actor_role}'. Must be 'Agent' or 'Admin'."

    # 2. Validate property_id -> ObjectId
    if isinstance(property_id, str):
        try:
            prop_oid = ObjectId(property_id)
        except (InvalidId, TypeError):
            return False, "Invalid property ID format."
    elif isinstance(property_id, ObjectId):
        prop_oid = property_id
    else:
        return False, "Invalid property ID format."

    # 3. For Agent actor: validate and resolve agent_id
    agent_oid = None
    if actor_role == "Agent":
        if isinstance(agent_id, str):
            try:
                agent_oid = ObjectId(agent_id)
            except (InvalidId, TypeError):
                return False, "Invalid agent ID format."
        elif isinstance(agent_id, ObjectId):
            agent_oid = agent_id
        else:
            return False, "Invalid agent ID format."

    now = datetime.now(timezone.utc)

    # 4. Build query filter ensuring non-Sold and ownership constraints
    query_filter = {
        "_id": prop_oid,
        "status": {"$ne": _TERMINAL_STATUS},
    }

    if actor_role == "Agent":
        query_filter["agent_id"] = agent_oid

    set_payload = {
        "status": _TERMINAL_STATUS,
        "updated_at": now,
    }

    # 5. Execute update_one() - documents are never deleted
    try:
        result = properties_collection.update_one(
            query_filter,
            {"$set": set_payload},
        )
    except PyMongoError as error:
        print("Database Error in remove_sold_property:", error)
        return False, "Database error occurred while updating the listing."
    except Exception as error:
        print("Unexpected Error in remove_sold_property:", error)
        return False, "An unexpected error occurred while updating the listing."

    # 6. Interpret the result
    if result.matched_count == 0:
        try:
            existing = properties_collection.find_one(
                {"_id": prop_oid},
                {"status": 1, "agent_id": 1},
            )
        except PyMongoError as error:
            print("Database Error in remove_sold_property fallback:", error)
            return False, "Database error occurred while updating the listing."
        except Exception as error:
            print("Unexpected Error in remove_sold_property fallback:", error)
            return False, "An unexpected error occurred while updating the listing."

        if existing is None:
            return False, "Property listing not found."

        if existing.get("status") == _TERMINAL_STATUS:
            return False, "Property is already marked as Sold."

        if actor_role == "Agent":
            return False, "You are not authorized to mark this property as Sold."

        return False, "Property listing could not be matched for update."

    return True, "Property listing marked as Sold successfully."
