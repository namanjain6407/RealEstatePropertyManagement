from datetime import datetime, timezone
from bson import ObjectId
from bson.errors import InvalidId
from pymongo.errors import PyMongoError

from database import db, client

# MongoDB collections
users_collection = db["users"]
agents_collection = db["agents"]


def get_pending_agents():
    """
    Fetch all agents whose approval_status is 'Pending'.
    Joins with the users collection to retrieve name and email.
    Returns a list of agent detail dictionaries.
    """
    try:
        pipeline = [
            {"$match": {"approval_status": "Pending"}},
            {
                "$lookup": {
                    "from": "users",
                    "localField": "user_id",
                    "foreignField": "_id",
                    "as": "user_info",
                }
            },
            {
                "$unwind": {
                    "path": "$user_info",
                    "preserveNullAndEmptyArrays": True,
                }
            },
            {"$sort": {"created_at": -1}},
        ]

        pending_agents = []
        for doc in agents_collection.aggregate(pipeline):
            user_info = doc.get("user_info") or {}
            pending_agents.append({
                "agent_id": str(doc["_id"]),
                "user_id": str(doc.get("user_id", "")),
                "name": user_info.get("name", "Unknown"),
                "email": user_info.get("email", "N/A"),
                "phone": doc.get("phone", ""),
                "agency_name": doc.get("agency_name", ""),
                "approval_status": doc.get("approval_status", "Pending"),
                "created_at": doc.get("created_at"),
            })

        return pending_agents

    except PyMongoError as error:
        print("Database Error in get_pending_agents:", error)
        return []
    except Exception as error:
        print("Unexpected Error in get_pending_agents:", error)
        return []


class _TransactionError(Exception):
    """Internal exception to safely abort transaction with an error message."""
    pass


def update_agent_approval(agent_id, decision):
    """
    Update agent approval status to 'Approved' or 'Rejected' using a transaction.
    Synchronizes the linked user's status:
      - 'Approved' -> users.status = 'Active'
      - 'Rejected' -> users.status = 'Rejected'
    Does not allow an already processed agent to be approved/rejected again.

    Returns:
        (success: bool, message: str)
    """
    # 1. Validate decision value
    if decision not in ["Approved", "Rejected"]:
        return False, f"Invalid decision '{decision}'. Must be 'Approved' or 'Rejected'."

    # 2. Validate agent_id format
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
    user_target_status = "Active" if decision == "Approved" else "Rejected"

    try:
        # Use a MongoDB session and multi-document transaction
        with client.start_session() as session:
            with session.start_transaction():
                # 3. Find agent and verify status inside transaction
                agent = agents_collection.find_one({"_id": agent_oid}, session=session)
                if not agent:
                    raise _TransactionError("Agent record not found.")

                current_status = agent.get("approval_status")
                if current_status != "Pending":
                    raise _TransactionError(f"Agent has already been processed with status '{current_status}'.")

                # 4. Find linked user and validate role
                user_id = agent.get("user_id")
                if not user_id:
                    raise _TransactionError("Agent record is missing a linked user reference.")

                user = users_collection.find_one({"_id": user_id}, session=session)
                if not user:
                    raise _TransactionError("Linked user account not found.")

                if user.get("role") != "Agent":
                    raise _TransactionError("Linked user account does not have the 'Agent' role.")

                # 5. Update agent record (ensuring it is still Pending)
                agent_update_result = agents_collection.update_one(
                    {"_id": agent_oid, "approval_status": "Pending"},
                    {"$set": {"approval_status": decision, "reviewed_at": now}},
                    session=session,
                )

                if agent_update_result.modified_count == 0:
                    raise _TransactionError("Agent approval status could not be updated or was already processed.")

                # 6. Update linked user account status and verify matched_count
                user_update_result = users_collection.update_one(
                    {"_id": user_id, "role": "Agent"},
                    {"$set": {"status": user_target_status, "updated_at": now}},
                    session=session,
                )

                if user_update_result.matched_count == 0:
                    raise _TransactionError("Linked user account could not be found or matched for update.")

        return True, f"Agent application has been {decision.lower()} successfully."

    except _TransactionError as err:
        return False, str(err)
    except PyMongoError as error:
        print("Database Error in update_agent_approval:", error)
        return False, "Database error occurred while updating agent approval."
    except Exception as error:
        print("Unexpected Error in update_agent_approval:", error)
        return False, "An unexpected error occurred while updating agent approval."
