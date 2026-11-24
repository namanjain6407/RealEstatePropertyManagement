"""
Inquiry Management Module for Real Estate Property Listing Management System.

Handles creation, retrieval, and status updates for property inquiries
using MongoDB Atlas. Follows defensive validation and explicit error handling.
"""

from datetime import datetime, timezone
from bson import ObjectId
from bson.errors import InvalidId
from pymongo.errors import PyMongoError

from database import db, client

# MongoDB collections
inquiries_collection = db["inquiries"]
properties_collection = db["properties"]
agents_collection = db["agents"]
users_collection = db["users"]

ALLOWED_INQUIRY_STATUSES = {"New", "Contacted", "Closed"}
ALLOWED_INQUIRY_ROLES = {"Agent", "Admin"}
ALLOWED_PROPERTY_INQUIRY_STATUSES = {"Available", "Under Contract"}


def create_inquiry(property_id, buyer_user_id, message, phone=None):
    """
    Create a new inquiry for an Available or Under Contract property listing.

    Authorization & Business Rules:
        - Only active users with role "Buyer" can submit inquiries.
        - Property must exist and must not be "Sold".
        - Only "Available" and "Under Contract" properties accept inquiries.
        - The assigned agent is derived directly from the property record.
        - The referenced agent must exist and have approval_status == "Approved".
        - Message must be a string between 5 and 1000 characters.
        - Phone is optional; if provided, must be a string with maximum 25 characters.
        - Initial status is always "New".
        - Timestamps created_at and updated_at are set to current UTC datetime.

    Args:
        property_id   (str | ObjectId): Target property's MongoDB _id.
        buyer_user_id (str | ObjectId): Authenticated buyer's user _id.
        message       (str):            Inquiry message content.
        phone         (str | None):     Optional buyer contact phone.

    Returns:
        tuple: (True, success_message, inquiry_id) or (False, error_message, None)
    """
    # 1. Validate property_id format
    if isinstance(property_id, str):
        try:
            prop_oid = ObjectId(property_id)
        except (InvalidId, TypeError):
            return False, "Invalid property ID format.", None
    elif isinstance(property_id, ObjectId):
        prop_oid = property_id
    else:
        return False, "Invalid property ID format.", None

    # 2. Validate buyer_user_id format
    if isinstance(buyer_user_id, str):
        try:
            buyer_oid = ObjectId(buyer_user_id)
        except (InvalidId, TypeError):
            return False, "Invalid buyer user ID format.", None
    elif isinstance(buyer_user_id, ObjectId):
        buyer_oid = buyer_user_id
    else:
        return False, "Invalid buyer user ID format.", None

    # 3. Validate message content
    if not isinstance(message, str):
        return False, "Message must be a string between 5 and 1000 characters.", None
    message_clean = message.strip()
    if len(message_clean) < 5 or len(message_clean) > 1000:
        return False, "Message must be between 5 and 1000 characters.", None

    # 4. Validate optional phone number
    phone_clean = None
    if phone is not None:
        if not isinstance(phone, str):
            return False, "Phone number must be a string.", None
        phone_stripped = phone.strip()
        if len(phone_stripped) > 25:
            return False, "Phone number must be 25 characters or less.", None
        if phone_stripped:
            phone_clean = phone_stripped

    try:
        # 5. Verify the Buyer exists, has role Buyer, and is Active
        buyer = users_collection.find_one({"_id": buyer_oid})
        if not buyer:
            return False, "Buyer account not found.", None
        if buyer.get("role") != "Buyer":
            return False, "User is not a Buyer.", None
        if buyer.get("status") != "Active":
            return False, "Buyer account is not active.", None

        # 6. Verify property exists and is eligible for inquiries
        prop = properties_collection.find_one({"_id": prop_oid})
        if not prop:
            return False, "Property listing not found.", None

        prop_status = prop.get("status")
        if prop_status == "Sold":
            return False, "Inquiries cannot be submitted for Sold properties.", None
        if prop_status not in ALLOWED_PROPERTY_INQUIRY_STATUSES:
            return False, "Inquiries are only accepted for Available or Under Contract properties.", None

        # 7. Derive agent_id from property document
        agent_id = prop.get("agent_id")
        if not agent_id:
            return False, "Property has no assigned agent.", None

        # 8. Verify referenced Agent exists and is Approved
        agent = agents_collection.find_one({"_id": agent_id})
        if not agent:
            return False, "Listing agent profile not found.", None
        if agent.get("approval_status") != "Approved":
            return False, "Listing agent is not approved.", None

        # 9. Construct and insert the inquiry document
        now = datetime.now(timezone.utc)
        inquiry_doc = {
            "property_id": prop_oid,
            "buyer_id": buyer_oid,
            "agent_id": agent_id,
            "message": message_clean,
            "status": "New",
            "created_at": now,
            "updated_at": now,
        }
        if phone_clean:
            inquiry_doc["phone"] = phone_clean

        insert_result = inquiries_collection.insert_one(inquiry_doc)
        return True, "Inquiry submitted successfully.", str(insert_result.inserted_id)

    except PyMongoError as error:
        print("Database Error in create_inquiry:", error)
        return False, "Database error occurred while submitting inquiry.", None
    except Exception as error:
        print("Unexpected Error in create_inquiry:", error)
        return False, "An unexpected error occurred while submitting inquiry.", None


def get_inquiries(actor_role, agent_id=None, status_filter=None, property_id=None):
    """
    Retrieve inquiries with linked property and buyer details.

    Authorization & Filtering Rules:
        - actor_role must be "Agent" or "Admin".
        - An Agent must provide a valid agent_id and can only see inquiries for their properties.
        - An Admin can retrieve inquiries across all properties.
        - Optional status_filter must be one of "New", "Contacted", "Closed".
        - Optional property_id restricts results to that specific property.
        - Results are sorted newest inquiries first (created_at descending).
        - Sensitive buyer details (password_hash) are never exposed.

    Args:
        actor_role    (str):                   "Agent" or "Admin".
        agent_id      (str | ObjectId | None): Required for Agent actors; ignored for Admin.
        status_filter (str | None):            Optional status ("New", "Contacted", "Closed").
        property_id   (str | ObjectId | None): Optional property _id to filter by.

    Returns:
        tuple: (True, inquiries_list) or (False, error_message)
    """
    # 1. Validate actor_role
    if not isinstance(actor_role, str) or actor_role not in ALLOWED_INQUIRY_ROLES:
        return False, f"Invalid actor role '{actor_role}'. Must be 'Agent' or 'Admin'."

    # 2. Validate agent_id for Agent actors
    agent_oid = None
    if actor_role == "Agent":
        if not agent_id:
            return False, "Agent ID is required for Agent actors."
        if isinstance(agent_id, str):
            try:
                agent_oid = ObjectId(agent_id)
            except (InvalidId, TypeError):
                return False, "Invalid agent ID format."
        elif isinstance(agent_id, ObjectId):
            agent_oid = agent_id
        else:
            return False, "Invalid agent ID format."

    # 3. Validate status_filter if supplied
    if status_filter is not None:
        if not isinstance(status_filter, str) or status_filter not in ALLOWED_INQUIRY_STATUSES:
            return (
                False,
                f"Invalid status filter '{status_filter}'. Allowed: {', '.join(sorted(ALLOWED_INQUIRY_STATUSES))}.",
            )

    # 4. Validate property_id if supplied
    prop_oid = None
    if property_id is not None:
        if isinstance(property_id, str):
            try:
                prop_oid = ObjectId(property_id)
            except (InvalidId, TypeError):
                return False, "Invalid property ID format."
        elif isinstance(property_id, ObjectId):
            prop_oid = property_id
        else:
            return False, "Invalid property ID format."

    # 5. Build match criteria
    match_criteria = {}
    if actor_role == "Agent":
        match_criteria["agent_id"] = agent_oid
    if status_filter is not None:
        match_criteria["status"] = status_filter
    if prop_oid is not None:
        match_criteria["property_id"] = prop_oid

    # 6. Build aggregation pipeline
    pipeline = []
    if match_criteria:
        pipeline.append({"$match": match_criteria})

    pipeline.extend([
        {"$sort": {"created_at": -1}},
        {
            "$lookup": {
                "from": "properties",
                "localField": "property_id",
                "foreignField": "_id",
                "as": "property_info",
            }
        },
        {
            "$unwind": {
                "path": "$property_info",
                "preserveNullAndEmptyArrays": True,
            }
        },
        {
            "$lookup": {
                "from": "users",
                "let": {"buyer_id": "$buyer_id"},
                "pipeline": [
                    {"$match": {"$expr": {"$eq": ["$_id", "$$buyer_id"]}}},
                    {"$project": {"_id": 0, "name": 1, "email": 1}},
                ],
                "as": "buyer_info",
            }
        },
        {
            "$unwind": {
                "path": "$buyer_info",
                "preserveNullAndEmptyArrays": True,
            }
        },
        {
            "$lookup": {
                "from": "agents",
                "localField": "agent_id",
                "foreignField": "_id",
                "as": "agent_info",
            }
        },
        {
            "$unwind": {
                "path": "$agent_info",
                "preserveNullAndEmptyArrays": True,
            }
        },
        {
            "$lookup": {
                "from": "users",
                "localField": "agent_info.user_id",
                "foreignField": "_id",
                "as": "agent_user",
            }
        },
        {
            "$unwind": {
                "path": "$agent_user",
                "preserveNullAndEmptyArrays": True,
            }
        },
    ])

    try:
        results = []
        for doc in inquiries_collection.aggregate(pipeline):
            prop_info = doc.get("property_info") or {}
            buyer_info = doc.get("buyer_info") or {}
            agent_info = doc.get("agent_info")
            agent_user = doc.get("agent_user") or {}

            agent_obj = None
            if agent_info and isinstance(agent_info, dict):
                agent_obj = {
                    "name": agent_user.get("name"),
                    "email": agent_user.get("email"),
                    "phone": agent_info.get("phone"),
                    "agency_name": agent_info.get("agency_name"),
                }

            # Construct safe, sanitized inquiry item (never exposing password_hash or internal secrets)
            item = {
                "inquiry_id": str(doc["_id"]),
                "property_id": str(doc.get("property_id", "")),
                "buyer_id": str(doc.get("buyer_id", "")),
                "agent_id": str(doc.get("agent_id", "")),
                "message": doc.get("message"),
                "phone": doc.get("phone"),
                "status": doc.get("status"),
                "created_at": doc.get("created_at"),
                "updated_at": doc.get("updated_at"),
                "property": {
                    "title": prop_info.get("title"),
                    "property_type": prop_info.get("property_type"),
                    "listing_type": prop_info.get("listing_type"),
                    "price": prop_info.get("price"),
                    "status": prop_info.get("status"),
                } if prop_info else None,
                "buyer": {
                    "name": buyer_info.get("name"),
                    "email": buyer_info.get("email"),
                } if buyer_info else None,
                "agent": agent_obj,
            }
            results.append(item)

        return True, results

    except PyMongoError as error:
        print("Database Error in get_inquiries:", error)
        return False, "Database error occurred while retrieving inquiries."
    except Exception as error:
        print("Unexpected Error in get_inquiries:", error)
        return False, "An unexpected error occurred while retrieving inquiries."


def update_inquiry_status(inquiry_id, actor_role, new_status, agent_id=None):
    """
    Update the status of an inquiry.

    Authorization & Business Rules:
        - actor_role must be "Agent" or "Admin".
        - new_status must be one of "New", "Contacted", "Closed".
        - An Agent may only update inquiries associated with their own agent_id.
        - An Admin may update any inquiry regardless of agent_id.
        - Sets updated_at to current UTC datetime.

    Args:
        inquiry_id (str | ObjectId): The inquiry's MongoDB _id.
        actor_role (str):            "Agent" or "Admin".
        new_status (str):            Target status ("New", "Contacted", "Closed").
        agent_id   (str | ObjectId | None): Required for Agent actors; ignored for Admin.

    Returns:
        tuple: (True, success_message) or (False, error_message)
    """
    # 1. Validate actor_role
    if not isinstance(actor_role, str) or actor_role not in ALLOWED_INQUIRY_ROLES:
        return False, f"Invalid actor role '{actor_role}'. Must be 'Agent' or 'Admin'."

    # 2. Validate new_status
    if not isinstance(new_status, str) or new_status not in ALLOWED_INQUIRY_STATUSES:
        return (
            False,
            f"Invalid inquiry status '{new_status}'. Allowed: {', '.join(sorted(ALLOWED_INQUIRY_STATUSES))}.",
        )

    # 3. Validate inquiry_id format
    if isinstance(inquiry_id, str):
        try:
            inq_oid = ObjectId(inquiry_id)
        except (InvalidId, TypeError):
            return False, "Invalid inquiry ID format."
    elif isinstance(inquiry_id, ObjectId):
        inq_oid = inquiry_id
    else:
        return False, "Invalid inquiry ID format."

    # 4. For Agent actor: validate agent_id
    agent_oid = None
    if actor_role == "Agent":
        if not agent_id:
            return False, "Agent ID is required for Agent actors."
        if isinstance(agent_id, str):
            try:
                agent_oid = ObjectId(agent_id)
            except (InvalidId, TypeError):
                return False, "Invalid agent ID format."
        elif isinstance(agent_id, ObjectId):
            agent_oid = agent_id
        else:
            return False, "Invalid agent ID format."

    # 5. Build query filter and update payload
    now = datetime.now(timezone.utc)
    query_filter = {"_id": inq_oid}
    if actor_role == "Agent":
        query_filter["agent_id"] = agent_oid

    update_payload = {
        "$set": {
            "status": new_status,
            "updated_at": now,
        }
    }

    # 6. Execute update
    try:
        result = inquiries_collection.update_one(query_filter, update_payload)
    except PyMongoError as error:
        print("Database Error in update_inquiry_status:", error)
        return False, "Database error occurred while updating inquiry status."
    except Exception as error:
        print("Unexpected Error in update_inquiry_status:", error)
        return False, "An unexpected error occurred while updating inquiry status."

    # 7. Check update result
    if result.matched_count == 0:
        try:
            existing = inquiries_collection.find_one({"_id": inq_oid})
        except PyMongoError as error:
            print("Database Error in update_inquiry_status fallback:", error)
            return False, "Database error occurred while updating inquiry status."
        except Exception as error:
            print("Unexpected Error in update_inquiry_status fallback:", error)
            return False, "An unexpected error occurred while updating inquiry status."

        if existing is None:
            return False, "Inquiry not found."

        if actor_role == "Agent" and existing.get("agent_id") != agent_oid:
            return False, "You are not authorized to update this inquiry."

        return False, "Inquiry could not be matched for update."

    return True, "Inquiry status updated successfully."

