from bson import ObjectId
from app.database import get_database

DONE_STATUSES   = ["Done"]
TODO_STATUSES   = {"To Do"}
IP_STATUSES     = {"In Progress", "In Review"}
DONE_SET        = set(DONE_STATUSES)


async def get_dashboard_summary(project_id: str) -> dict:
    db  = get_database()
    pid = ObjectId(project_id)

    # ── 1. Single aggregation across all STORY / TASK / BUG issues ──────────
    rows = await db.issues.aggregate([
        {
            "$match": {
                "projectId": pid,
                "type": {"$in": ["STORY", "TASK", "BUG"]},
                "isDeleted": False,
            }
        },
        {
            "$group": {
                "_id": {"type": "$type", "status": "$status", "priority": "$priority"},
                "count": {"$sum": 1},
            }
        },
    ]).to_list(length=None)

    total_stories = total_tasks = total_bugs = 0
    open_bugs = critical_bugs = 0
    todo = in_progress = done = 0

    for row in rows:
        itype    = row["_id"]["type"]
        status   = row["_id"].get("status") or ""
        priority = row["_id"].get("priority") or ""
        count    = row["count"]

        if itype == "STORY":
            total_stories += count
        elif itype == "TASK":
            total_tasks += count
        elif itype == "BUG":
            total_bugs += count
            if status not in DONE_SET:
                open_bugs += count
                if priority in ("CRITICAL", "HIGH"):
                    critical_bugs += count

        if status in TODO_STATUSES:
            todo += count
        elif status in IP_STATUSES:
            in_progress += count
        elif status in DONE_SET:
            done += count

    # ── 2. Fetch epics ───────────────────────────────────────────────────────
    epics_raw = await db.issues.find(
        {"type": "EPIC", "projectId": pid, "isDeleted": False},
        {"_id": 1, "name": 1, "status": 1, "ownerId": 1},
    ).sort("createdAt", -1).to_list(length=200)

    total_epics  = len(epics_raw)
    active_epics = [e for e in epics_raw if e.get("status") != "Done"]

    # ── 3. Batch completion percentages (one aggregation for all epics) ──────
    completion_map: dict = {}
    if active_epics:
        epic_ids = [e["_id"] for e in active_epics]
        comp_rows = await db.issues.aggregate([
            {
                "$match": {
                    "epicId": {"$in": epic_ids},
                    "type": {"$in": ["STORY", "TASK", "BUG"]},
                    "isDeleted": False,
                }
            },
            {
                "$group": {
                    "_id": "$epicId",
                    "total": {"$sum": 1},
                    "done_count": {
                        "$sum": {"$cond": [{"$in": ["$status", DONE_STATUSES]}, 1, 0]}
                    },
                }
            },
        ]).to_list(length=None)

        for r in comp_rows:
            t = r["total"]
            d = r["done_count"]
            completion_map[r["_id"]] = round((d / t) * 100, 1) if t > 0 else 0.0

    # ── 4. Batch-fetch owners ────────────────────────────────────────────────
    owner_ids = list({e["ownerId"] for e in active_epics if e.get("ownerId")})
    owner_map: dict = {}
    if owner_ids:
        for u in await db.users.find(
            {"_id": {"$in": owner_ids}}, {"firstName": 1, "lastName": 1}
        ).to_list(length=len(owner_ids)):
            owner_map[u["_id"]] = {
                "id": str(u["_id"]),
                "firstName": u["firstName"],
                "lastName": u["lastName"],
            }

    epic_progress = []
    for e in active_epics:
        ep: dict = {
            "id": str(e["_id"]),
            "name": e.get("name") or "",
            "status": e.get("status") or "",
            "completionPercentage": completion_map.get(e["_id"], 0.0),
        }
        if e.get("ownerId") and e["ownerId"] in owner_map:
            ep["owner"] = owner_map[e["ownerId"]]
        epic_progress.append(ep)

    # ── 5. Unassigned backlog items ──────────────────────────────────────────
    unassigned_backlog = await db.backlog_items.count_documents({
        "projectId": pid,
        "status": {"$ne": "Closed"},
        "$or": [{"assigneeId": {"$exists": False}}, {"assigneeId": None}],
        "isDeleted": {"$ne": True},
    })

    return {
        "totalEpics":        total_epics,
        "activeEpics":       len(active_epics),
        "totalStories":      total_stories,
        "totalTasks":        total_tasks,
        "totalBugs":         total_bugs,
        "openBugs":          open_bugs,
        "criticalBugs":      critical_bugs,
        "unassignedBacklog": unassigned_backlog,
        "workDistribution":  {"todo": todo, "inProgress": in_progress, "done": done},
        "epicProgress":      epic_progress,
    }
