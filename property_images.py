"""
Property Images Module for Real Estate Property Listing Management System.

Handles validation, upload, retrieval, and deletion of property images
using MongoDB Atlas GridFS (property_images bucket) and property document references.
"""

import io
import os
from datetime import datetime, timezone
from bson import ObjectId
from bson.errors import InvalidId
from pymongo.errors import PyMongoError
from werkzeug.utils import secure_filename
import gridfs
from gridfs.errors import NoFile

import database
from database import db, fs_bucket

# MongoDB collections
properties_collection = db["properties"]

# Constraints
MAX_IMAGES_PER_PROPERTY = 5
MAX_IMAGE_SIZE_BYTES = 2 * 1024 * 1024  # 2,097,152 bytes (2 MB)

# Supported image types and their extensions
SUPPORTED_MIME_TYPES = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}


def _detect_image_type(file_bytes: bytes) -> str | None:
    """
    Validate file magic bytes to verify actual image format.
    Supports JPEG, PNG, and WebP.
    """
    if len(file_bytes) < 12:
        return None

    # JPEG: starts with FF D8 FF
    if file_bytes[:3] == b"\xff\xd8\xff":
        return "image/jpeg"

    # PNG: starts with 89 50 4E 47 0D 0A 1A 0A
    if file_bytes[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"

    # WebP: RIFF header (bytes 0-3) and WEBP identifier (bytes 8-11)
    if file_bytes[:4] == b"RIFF" and file_bytes[8:12] == b"WEBP":
        return "image/webp"

    return None


def _get_fs_bucket():
    """Retrieve current fs_bucket handle (supports test mocking)."""
    return getattr(database, "fs_bucket", fs_bucket)


def _safe_delete_gridfs_file(bucket, file_id):
    """Safely delete a GridFS file without crashing if missing or erroring."""
    if bucket is None or file_id is None:
        return
    try:
        bucket.delete(file_id)
    except NoFile:
        pass
    except Exception as cleanup_err:
        print(f"Warning: Failed to cleanup GridFS file {file_id}: {cleanup_err}")


def _safe_unmark_deletion_pending(prop_oid, file_oid, is_admin, agent_oid):
    """Attempt to remove deletion_pending marker if GridFS deletion fails."""
    try:
        unmark_filter = {
            "_id": prop_oid,
            "images": {
                "$elemMatch": {
                    "$or": [
                        {"file_id": file_oid},
                        {"public_id": str(file_oid)},
                    ]
                }
            }
        }
        if not is_admin:
            unmark_filter["agent_id"] = agent_oid

        properties_collection.update_one(
            unmark_filter,
            {
                "$unset": {"images.$.deletion_pending": ""},
                "$set": {"updated_at": datetime.now(timezone.utc)},
            }
        )
    except Exception as unmark_err:
        print(f"Warning: Failed to unmark deletion_pending for file {file_oid}: {unmark_err}")


def upload_property_image(property_id, agent_id, file, is_admin=False):
    """
    Upload an image for a property listing to GridFS and record its reference.

    Rules:
        - Max 5 images per property.
        - Max 2 MB per image.
        - Allowed formats: JPEG, PNG, WebP (magic bytes validated).
        - Property must exist and must not be "Sold".
        - Agents can only upload to their own listings.
        - Admins can upload to any non-Sold listing.
        - Uses conditional update to prevent exceeding 5 images during concurrent uploads.
        - Automatically cleans up GridFS file if property update fails.

    Security & Authorization Contract:
        - `is_admin` must be supplied ONLY by trusted backend logic.
        - API routes MUST derive the caller's identity and role from the authenticated
          session (e.g. session['user_id']), verify active account status in MongoDB,
          and derive agent_id from the database agent profile.
        - NEVER accept or trust client-supplied request-body role or is_admin values.

    Args:
        property_id: str | ObjectId
        agent_id:    str | ObjectId | None
        file:        FileStorage | bytes | file-like object
        is_admin:    bool (defaults to False; enforced strict boolean)

    Returns:
        tuple: (True, success_message, image_record) or (False, error_message, None)
    """
    # Strictly enforce boolean for is_admin to reject untrusted/untyped inputs
    is_admin = (is_admin is True)

    # 1. Validate property_id
    if isinstance(property_id, str):
        try:
            prop_oid = ObjectId(property_id)
        except (InvalidId, TypeError):
            return False, "Invalid property ID format.", None
    elif isinstance(property_id, ObjectId):
        prop_oid = property_id
    else:
        return False, "Invalid property ID format.", None

    # 2. Validate agent_id when not admin
    agent_oid = None
    if not is_admin:
        if isinstance(agent_id, str):
            try:
                agent_oid = ObjectId(agent_id)
            except (InvalidId, TypeError):
                return False, "Invalid agent ID format.", None
        elif isinstance(agent_id, ObjectId):
            agent_oid = agent_id
        else:
            return False, "Invalid agent ID format.", None
    else:
        if agent_id is not None:
            if isinstance(agent_id, str):
                try:
                    agent_oid = ObjectId(agent_id)
                except (InvalidId, TypeError):
                    agent_oid = None
            elif isinstance(agent_id, ObjectId):
                agent_oid = agent_id

    # 3. Validate file presence
    if file is None:
        return False, "No file provided.", None

    # 4. Extract filename and raw bytes
    filename = getattr(file, "filename", None) or getattr(file, "name", None)

    try:
        if isinstance(file, bytes):
            file_bytes = file
        elif hasattr(file, "read"):
            if hasattr(file, "seek"):
                file.seek(0)
            file_bytes = file.read()
            if hasattr(file, "seek"):
                file.seek(0)
        else:
            return False, "Invalid file format.", None
    except Exception as read_err:
        print("Error reading upload file data:", read_err)
        return False, "Failed to read upload file data.", None

    if not isinstance(file_bytes, bytes):
        return False, "Invalid file data.", None

    # 5. Validate file size
    if len(file_bytes) == 0:
        return False, "File is empty.", None

    if len(file_bytes) > MAX_IMAGE_SIZE_BYTES:
        return False, f"File size exceeds maximum allowed size of {MAX_IMAGE_SIZE_BYTES} bytes (2 MB).", None

    # 6. Validate magic bytes / image format
    content_type = _detect_image_type(file_bytes)
    if not content_type:
        return False, "Unsupported or invalid image file format. Only JPEG, PNG, and WebP are allowed.", None

    # 7. Check property existence and status in MongoDB
    try:
        prop = properties_collection.find_one({"_id": prop_oid})
    except PyMongoError as error:
        print("Database error in upload_property_image (property lookup):", error)
        return False, "Database error occurred while verifying the property.", None
    except Exception as error:
        print("Unexpected error in upload_property_image (property lookup):", error)
        return False, "An unexpected error occurred while verifying the property.", None

    if not prop:
        return False, "Property listing not found.", None

    if prop.get("status") == "Sold":
        return False, "Cannot upload images to a Sold property.", None

    if not is_admin:
        if prop.get("agent_id") != agent_oid:
            return False, "You are not authorized to upload images for this property.", None

    current_images = prop.get("images", [])
    if isinstance(current_images, list) and len(current_images) >= MAX_IMAGES_PER_PROPERTY:
        return False, f"Maximum limit of {MAX_IMAGES_PER_PROPERTY} images per property reached.", None

    # 8. Prepare clean filename
    ext = SUPPORTED_MIME_TYPES[content_type]
    clean_name = secure_filename(filename) if filename else ""
    if not clean_name:
        clean_name = f"property_{prop_oid}_{int(datetime.now(timezone.utc).timestamp())}.{ext}"

    # 9. Upload binary stream to GridFS
    bucket = _get_fs_bucket()
    file_metadata = {
        "property_id": prop_oid,
        "uploader_id": agent_oid if agent_oid else "admin",
        "uploader_role": "Admin" if is_admin else "Agent",
        "content_type": content_type,
    }

    try:
        file_id = bucket.upload_from_stream(
            clean_name,
            file_bytes,
            metadata=file_metadata,
        )
    except PyMongoError as error:
        print("Database error during GridFS upload:", error)
        return False, "Database error occurred while uploading the image file.", None
    except Exception as error:
        print("Unexpected error during GridFS upload:", error)
        return False, "An unexpected error occurred while uploading the image file.", None

    # 10. Perform atomic conditional update on property document
    now = datetime.now(timezone.utc)
    url = f"/api/properties/images/{file_id}"

    image_record = {
        "file_id": file_id,
        "public_id": str(file_id),
        "filename": clean_name,
        "content_type": content_type,
        "size_bytes": len(file_bytes),
        "uploaded_at": now,
        "url": url,
    }

    update_filter = {
        "_id": prop_oid,
        "status": {"$ne": "Sold"},
        "images.4": {"$exists": False},
    }
    if not is_admin:
        update_filter["agent_id"] = agent_oid

    update_payload = {
        "$push": {"images": image_record},
        "$set": {"updated_at": now},
    }

    try:
        update_result = properties_collection.update_one(update_filter, update_payload)
    except PyMongoError as error:
        print("Database error updating property image reference:", error)
        _safe_delete_gridfs_file(bucket, file_id)
        return False, "Database error occurred while updating the property listing.", None
    except Exception as error:
        print("Unexpected error updating property image reference:", error)
        _safe_delete_gridfs_file(bucket, file_id)
        return False, "An unexpected error occurred while updating the property listing.", None

    # 11. Verify atomic update succeeded
    if update_result.matched_count == 0:
        # Atomic update failed (concurrent limit reached or property modified) -> cleanup GridFS
        _safe_delete_gridfs_file(bucket, file_id)

        try:
            latest = properties_collection.find_one({"_id": prop_oid})
        except Exception:
            latest = None

        if not latest:
            return False, "Property listing not found.", None
        if latest.get("status") == "Sold":
            return False, "Cannot upload images to a Sold property.", None
        if not is_admin and latest.get("agent_id") != agent_oid:
            return False, "You are not authorized to upload images for this property.", None
        if len(latest.get("images", [])) >= MAX_IMAGES_PER_PROPERTY:
            return False, f"Maximum limit of {MAX_IMAGES_PER_PROPERTY} images per property reached.", None

        return False, "Failed to update property listing with image reference.", None

    return True, "Image uploaded successfully.", image_record


def get_image_file(file_id):
    """
    Retrieve an image file download stream from GridFS.

    Rules:
        - Validates file_id as ObjectId.
        - Ensures image belongs to a property reference before returning it (no leaking arbitrary files).
        - Returns download stream and content type.
        - Returns not-found result if missing in references or storage.

    Args:
        file_id: str | ObjectId

    Returns:
        tuple: (True, download_stream, content_type) or (False, error_message, None)
    """
    # 1. Validate file_id
    if isinstance(file_id, str):
        try:
            file_oid = ObjectId(file_id)
        except (InvalidId, TypeError):
            return False, "Invalid image file ID format.", None
    elif isinstance(file_id, ObjectId):
        file_oid = file_id
    else:
        return False, "Invalid image file ID format.", None

    # 2. Verify image belongs to a property reference (excluding deletion_pending references)
    try:
        prop = properties_collection.find_one(
            {
                "images": {
                    "$elemMatch": {
                        "$or": [
                            {"file_id": file_oid},
                            {"public_id": str(file_oid)},
                        ],
                        "deletion_pending": {"$ne": True},
                    }
                }
            },
            {"images.$": 1, "status": 1}
        )
    except PyMongoError as error:
        print("Database error in get_image_file (lookup):", error)
        return False, "Database error occurred while retrieving the image.", None
    except Exception as error:
        print("Unexpected error in get_image_file (lookup):", error)
        return False, "An unexpected error occurred while retrieving the image.", None

    if not prop:
        return False, "Image not found.", None

    # Defensive check on returned matched image
    images = prop.get("images", [])
    if not images or not isinstance(images[0], dict) or images[0].get("deletion_pending") is True:
        return False, "Image not found.", None

    # 3. Determine content type from property reference
    content_type = images[0].get("content_type", "application/octet-stream")

    # 4. Open GridFS download stream
    bucket = _get_fs_bucket()
    try:
        grid_out = bucket.open_download_stream(file_oid)
    except NoFile:
        return False, "Image file not found in storage.", None
    except PyMongoError as error:
        print("Database error in get_image_file (open stream):", error)
        return False, "Database error occurred while opening the image stream.", None
    except Exception as error:
        print("Unexpected error in get_image_file (open stream):", error)
        return False, "An unexpected error occurred while opening the image stream.", None

    # Fallback to metadata content_type if available on GridOut
    if hasattr(grid_out, "metadata") and grid_out.metadata and "content_type" in grid_out.metadata:
        content_type = grid_out.metadata["content_type"]

    return True, grid_out, content_type


def delete_property_image(property_id, file_id, agent_id=None, is_admin=False):
    """
    Delete a property image from GridFS and remove its reference from the property.

    Rules:
        - Property must exist and image reference must belong to that property.
        - Agent can delete only from their own property.
        - Admin can delete from any eligible property.
        - Rejects deletion from Sold properties.
        - Removes GridFS file and reference safely.
        - Handles missing files/references gracefully without crashing.

    Security & Authorization Contract:
        - `is_admin` must be supplied ONLY by trusted backend logic.
        - API routes MUST derive the caller's identity and role from the authenticated
          session, verify active account status in MongoDB, and derive agent_id from
          the database agent profile.
        - NEVER accept or trust client-supplied request-body role or is_admin values.

    Args:
        property_id: str | ObjectId
        file_id:     str | ObjectId
        agent_id:    str | ObjectId | None
        is_admin:    bool (defaults to False; enforced strict boolean)

    Returns:
        tuple: (True, success_message) or (False, error_message)
    """
    # Strictly enforce boolean for is_admin to reject untrusted/untyped inputs
    is_admin = (is_admin is True)

    # 1. Validate property_id
    if isinstance(property_id, str):
        try:
            prop_oid = ObjectId(property_id)
        except (InvalidId, TypeError):
            return False, "Invalid property ID format."
    elif isinstance(property_id, ObjectId):
        prop_oid = property_id
    else:
        return False, "Invalid property ID format."

    # 2. Validate file_id
    if isinstance(file_id, str):
        try:
            file_oid = ObjectId(file_id)
        except (InvalidId, TypeError):
            return False, "Invalid image file ID format."
    elif isinstance(file_id, ObjectId):
        file_oid = file_id
    else:
        return False, "Invalid image file ID format."

    # 3. Validate agent_id when not admin
    agent_oid = None
    if not is_admin:
        if isinstance(agent_id, str):
            try:
                agent_oid = ObjectId(agent_id)
            except (InvalidId, TypeError):
                return False, "Invalid agent ID format."
        elif isinstance(agent_id, ObjectId):
            agent_oid = agent_id
        else:
            return False, "Invalid agent ID format."

    # 4. Lookup property
    try:
        prop = properties_collection.find_one({"_id": prop_oid})
    except PyMongoError as error:
        print("Database error in delete_property_image (property lookup):", error)
        return False, "Database error occurred while verifying the property."
    except Exception as error:
        print("Unexpected error in delete_property_image (property lookup):", error)
        return False, "An unexpected error occurred while verifying the property."

    if not prop:
        return False, "Property listing not found."

    if prop.get("status") == "Sold":
        return False, "Cannot delete images from a Sold property."

    if not is_admin:
        if prop.get("agent_id") != agent_oid:
            return False, "You are not authorized to delete images from this property."

    # 5. Check if the image reference belongs to this property
    images = prop.get("images", [])
    has_image = any(
        isinstance(img, dict) and (img.get("file_id") == file_oid or img.get("public_id") == str(file_oid))
        for img in images
    )
    if not has_image:
        return False, "Image reference not found on this property."

    # 6. Step 1: Mark matching image reference as deletion_pending: true
    now = datetime.now(timezone.utc)
    mark_filter = {
        "_id": prop_oid,
        "status": {"$ne": "Sold"},
        "images": {
            "$elemMatch": {
                "$or": [
                    {"file_id": file_oid},
                    {"public_id": str(file_oid)},
                ]
            }
        }
    }
    if not is_admin:
        mark_filter["agent_id"] = agent_oid

    mark_payload = {
        "$set": {
            "images.$.deletion_pending": True,
            "updated_at": now,
        }
    }

    try:
        mark_res = properties_collection.update_one(mark_filter, mark_payload)
    except PyMongoError as error:
        print("Database error marking image deletion_pending:", error)
        return False, "Database error occurred while updating the property listing."
    except Exception as error:
        print("Unexpected error marking image deletion_pending:", error)
        return False, "An unexpected error occurred while updating the property listing."

    if mark_res.matched_count == 0:
        return False, "Property or image reference not found for deletion."

    # 7. Step 2: Attempt GridFS deletion
    bucket = _get_fs_bucket()
    try:
        bucket.delete(file_oid)
    except NoFile:
        # File is already missing in GridFS, proceed to remove property reference
        pass
    except PyMongoError as error:
        print("Database error deleting GridFS file:", error)
        # Step 3: GridFS failed -> keep reference, remove deletion_pending marker if possible
        _safe_unmark_deletion_pending(prop_oid, file_oid, is_admin, agent_oid)
        return False, "Database error occurred while deleting the image file."
    except Exception as error:
        print("Unexpected error deleting GridFS file:", error)
        # Step 3: GridFS failed -> keep reference, remove deletion_pending marker if possible
        _safe_unmark_deletion_pending(prop_oid, file_oid, is_admin, agent_oid)
        return False, "An unexpected error occurred while deleting the image file."

    # 8. Step 4: GridFS deletion succeeded (or already missing) -> remove property reference
    pull_filter = {
        "_id": prop_oid,
        "status": {"$ne": "Sold"},
        "$or": [
            {"images.file_id": file_oid},
            {"images.public_id": str(file_oid)},
        ],
    }
    if not is_admin:
        pull_filter["agent_id"] = agent_oid

    pull_payload = {
        "$pull": {
            "images": {
                "$or": [
                    {"file_id": file_oid},
                    {"public_id": str(file_oid)},
                ]
            }
        },
        "$set": {"updated_at": datetime.now(timezone.utc)},
    }

    try:
        pull_result = properties_collection.update_one(pull_filter, pull_payload)
    except PyMongoError as error:
        print("Database error removing property image reference:", error)
        # Step 5: Keep deletion_pending reference so backend can identify/clean up later
        return False, "Database error occurred while updating the property listing."
    except Exception as error:
        print("Unexpected error removing property image reference:", error)
        # Step 5: Keep deletion_pending reference so backend can identify/clean up later
        return False, "An unexpected error occurred while updating the property listing."

    if pull_result.matched_count == 0:
        return False, "Property or image reference not found for deletion."

    return True, "Image deleted successfully."
