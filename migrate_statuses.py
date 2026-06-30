"""
One-time migration: normalize legacy issue statuses to the four canonical
Kanban status strings (To Do / In Progress / In Review / Done).

Run from the Backend directory:
    python migrate_statuses.py

Dry-run mode (no writes):
    python migrate_statuses.py --dry-run
"""
import os
import sys
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
MONGODB_URI = os.environ.get("MONGODB_URI")
if not MONGODB_URI:
    sys.exit("ERROR: MONGODB_URI not set in .env")

DRY_RUN = "--dry-run" in sys.argv

STATUS_MAP = {
    # STORY / TASK uppercase codes (old StoryForm / TaskForm defaults)
    "TODO":               "To Do",
    "IN_PROGRESS":        "In Progress",
    "IN_REVIEW":          "In Review",
    "DONE":               "Done",
    # BUG legacy state-machine values
    "Open":               "To Do",
    "Fixed":              "Done",
    "Ready for Retest":   "Done",
    "Closed":             "Done",
    "Reopened":           "In Progress",
}

TARGET_TYPES = ["STORY", "TASK", "BUG"]

client = MongoClient(MONGODB_URI)
db = client.get_database("pmx")

print(f"{'[DRY RUN] ' if DRY_RUN else ''}Migrating issue statuses in collection: pmx.issues\n")

total_updated = 0
for old_status, new_status in STATUS_MAP.items():
    count = db.issues.count_documents(
        {"type": {"$in": TARGET_TYPES}, "status": old_status, "isDeleted": False}
    )
    if count == 0:
        continue
    if not DRY_RUN:
        result = db.issues.update_many(
            {"type": {"$in": TARGET_TYPES}, "status": old_status, "isDeleted": False},
            {"$set": {"status": new_status}},
        )
        modified = result.modified_count
    else:
        modified = count

    print(f"  {old_status!r:25s} -> {new_status!r:15s}  ({modified} document{'s' if modified != 1 else ''})")
    total_updated += modified

print(f"\n{'Would update' if DRY_RUN else 'Updated'} {total_updated} document(s) total.")
client.close()
