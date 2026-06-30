"""
Collection: issues  (polymorphic — single collection, multiple document shapes)

All work items share this one collection. The `type` field acts as the
discriminator. Queries always include `{ "type": <value> }` to target a
specific shape.

Supported types and their additional fields:
  EPIC    — top-level grouping; owns Stories, Tasks, and Bugs
  STORY   — user story; belongs to an Epic; has acceptance criteria
  TASK    — engineering task; belongs to an Epic
  BUG     — defect report; optional parent (Epic / Story / Task)
  SUBTASK — child work item; belongs to exactly one Story, Task, or Bug
           (Story→Subtask/Task/Bug | Task→Subtask/Bug | Bug→Subtask only)

Required base fields (SoT §11) are present on every document regardless of type.
"""

from pymongo import ASCENDING, DESCENDING

COLLECTION = "issues"

# ---------------------------------------------------------------------------
# Common fields (all types)
# ---------------------------------------------------------------------------
SCHEMA_COMMON = {
    "_id":        "ObjectId  — auto-generated",
    "type":       "str       — EPIC | STORY | TASK | BUG | SUBTASK (discriminator)",
    "projectId":  "ObjectId  — ref: projects._id",
    "title":      "str       — short summary",
    "description":"str|None  — rich text / markdown",
    "status":     "str       — label from projects.workflowStatuses[].label",
    "priority":   "str|None  — LOW | MEDIUM | HIGH | CRITICAL (omitted on SUBTASK)",
    "assigneeId": "ObjectId|None — ref: users._id",
    "storyPoints":"int|None  — effort estimate (omitted on SUBTASK)",

    # --- SoT §11 required base fields ---
    "createdAt":  "datetime  — UTC, set on insert, never modified",
    "updatedAt":  "datetime  — UTC, updated on every modification",
    "createdBy":  "ObjectId|None — ref: users._id",
    "updatedBy":  "ObjectId|None — ref: users._id",
    "isDeleted":  "bool      — default False",
    "deletedAt":  "datetime|None",
    "deletedBy":  "ObjectId|None — ref: users._id",
}

# ---------------------------------------------------------------------------
# Type-specific extra fields
# ---------------------------------------------------------------------------
SCHEMA_EPIC = {
    **SCHEMA_COMMON,
    # type = "EPIC"
    "status":        "str       — Open | In Progress | Done | Cancelled",
    "ownerId":       "ObjectId|None — ref: users._id (Epic owner / champion)",
    "targetRelease": "str|None  — free-text release label",
    # computed at read-time, never stored:
    # completionPercentage = count(done children) / count(all children) * 100
}

SCHEMA_STORY = {
    **SCHEMA_COMMON,
    # type = "STORY"
    "epicId":              "ObjectId|None — ref: issues._id where type=EPIC",
    "sprintId":            "ObjectId|None — ref: sprints._id",
    "asA":                 "str|None  — user story: 'As a ...'",
    "iWant":               "str|None  — user story: 'I want ...'",
    "soThat":              "str|None  — user story: 'So that ...'",
    "acceptanceCriteria":  """
        [
          {
            "id":    str,   # client-generated uuid
            "given": str,
            "when":  str,
            "then":  str
          }
        ]
    """,
}

SCHEMA_TASK = {
    **SCHEMA_COMMON,
    # type = "TASK"
    "epicId":         "ObjectId|None — ref: issues._id where type=EPIC",
    "sprintId":       "ObjectId|None — ref: sprints._id",
    "estimatedHours": "float|None",
    "actualHours":    "float|None",
    "dueDate":        "str|None  — ISO 8601 date-only (YYYY-MM-DD)",
}

SCHEMA_BUG = {
    **SCHEMA_COMMON,
    # type = "BUG"
    "status":            "str — Open | In Progress | Fixed | Ready for Retest | Closed | Reopened",
    "epicId":            "ObjectId|None — ref: issues._id where type=EPIC",
    "sprintId":          "ObjectId|None — ref: sprints._id",
    "stepsToReproduce":  "str|None",
    "expectedResult":    "str|None",
    "actualResult":      "str|None",
    "severity":          "str       — LOW | MEDIUM | HIGH | CRITICAL",
    "environment":       "str|None  — Dev | Staging | Production",
    "browserOs":         "str|None  — free text",
    "parentId":          "ObjectId|None — ref: issues._id (Epic|Story|Task)",
    "parentType":        "str|None  — EPIC | STORY | TASK",
    "reporterId":        "ObjectId|None — ref: users._id (auto-set to creator)",
    "closedAt":          "datetime|None — set when status→Closed; guards 30-day reopen window",
    "transitionReason":  "str|None  — optional reason supplied on transition",
}

SCHEMA_SUBTASK = {
    **SCHEMA_COMMON,
    # type = "SUBTASK"
    # priority and storyPoints are omitted for subtasks
    "parentId":       "ObjectId  — ref: issues._id (Story|Task|Bug) — required",
    "parentType":     "str       — stories | tasks | bugs",
    # Allowed combinations (hierarchy constraint):
    #   stories → SUBTASK | TASK | BUG
    #   tasks   → SUBTASK | BUG
    #   bugs    → SUBTASK
    "childItemType":  "str       — SUBTASK | TASK | BUG",
    "dueDate":        "str|None",
    "severity":       "str|None — LOW | MEDIUM | HIGH | CRITICAL",
    "estimatedHours": "float|None",
}

# ---------------------------------------------------------------------------
# Index definitions
# ---------------------------------------------------------------------------
INDEXES = [
    # Primary list query per project + type, newest first
    {
        "keys":    [("projectId", ASCENDING), ("type", ASCENDING), ("isDeleted", ASCENDING), ("createdAt", DESCENDING)],
        "options": {"name": "idx_issues_project_type_list"},
    },
    # Epic children: all Stories/Tasks/Bugs under an Epic
    {
        "keys":    [("epicId", ASCENDING), ("type", ASCENDING), ("isDeleted", ASCENDING)],
        "options": {"name": "idx_issues_epicId", "sparse": True},
    },
    # Sprint board: all work items in a sprint
    {
        "keys":    [("sprintId", ASCENDING), ("type", ASCENDING), ("isDeleted", ASCENDING)],
        "options": {"name": "idx_issues_sprintId", "sparse": True},
    },
    # Subtask lookup by parent
    {
        "keys":    [("parentId", ASCENDING), ("isDeleted", ASCENDING)],
        "options": {"name": "idx_issues_parentId", "sparse": True},
    },
    # Assignee filter
    {
        "keys":    [("assigneeId", ASCENDING), ("isDeleted", ASCENDING)],
        "options": {"name": "idx_issues_assigneeId", "sparse": True},
    },
    # Status filter (within project + type)
    {
        "keys":    [("projectId", ASCENDING), ("type", ASCENDING), ("status", ASCENDING)],
        "options": {"name": "idx_issues_status"},
    },
    # Cursor pagination (default sort: _id descending is handled by MongoDB natively)
]


class IssueModel:
    collection    = COLLECTION
    schema_common = SCHEMA_COMMON
    schema_epic   = SCHEMA_EPIC
    schema_story  = SCHEMA_STORY
    schema_task   = SCHEMA_TASK
    schema_bug    = SCHEMA_BUG
    schema_subtask= SCHEMA_SUBTASK
    indexes       = INDEXES

    @classmethod
    async def ensure_indexes(cls, db) -> None:
        col = db[cls.collection]
        for idx in cls.indexes:
            await col.create_index(idx["keys"], **idx["options"])
