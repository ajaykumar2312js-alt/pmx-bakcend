from typing import Optional, List, Dict, Any, Literal
from pydantic import BaseModel, Field, model_validator
from datetime import datetime

# Common Models
class UserRef(BaseModel):
    id: str
    firstName: str
    lastName: str
    avatarUrl: Optional[str] = None

class WorkflowStatus(BaseModel):
    label: str
    category: str  # 'TODO' | 'IN_PROGRESS' | 'DONE'
    color: Optional[str] = None
    order: Optional[int] = None

class ProjectBase(BaseModel):
    name: str
    key: str
    description: Optional[str] = None
    startDate: Optional[str] = None
    endDate: Optional[str] = None
    status: Optional[str] = None
    workflowStatuses: List[WorkflowStatus] = []
    poId: Optional[str] = None
    teamIds: Optional[List[str]] = []

class ProjectResponse(ProjectBase):
    id: str
    po: Optional[UserRef] = None
    team: Optional[List[UserRef]] = []
    createdAt: datetime
    updatedAt: datetime

# Sprint Models
class CompleteSprintPayload(BaseModel):
    action: str = "move_to_backlog"  # "move_to_backlog" | "move_to_sprint"
    nextSprintId: Optional[str] = None


class SprintPayload(BaseModel):
    name: Optional[str] = None
    goal: Optional[str] = None
    startDate: Optional[str] = None
    endDate: Optional[str] = None
    status: Optional[str] = None
    assigneeId: Optional[str] = None
    priority: Optional[Literal["LOW", "MEDIUM", "HIGH"]] = None
    teamCapacity: Optional[int] = None

class SprintResponse(SprintPayload):
    id: str
    projectId: str
    createdAt: datetime
    updatedAt: datetime

# Backlog Models
class CreateBacklogItemPayload(BaseModel):
    title: str
    description: Optional[str] = None
    priority: Literal["LOW", "MEDIUM", "HIGH"]
    status: str
    type: Optional[str] = None
    sprintId: Optional[str] = None
    assigneeId: Optional[str] = None

class UpdateBacklogItemPayload(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[Literal["LOW", "MEDIUM", "HIGH"]] = None
    status: Optional[str] = None
    type: Optional[str] = None
    sprintId: Optional[str] = None
    assigneeId: Optional[str] = None

class BacklogItemResponse(CreateBacklogItemPayload):
    id: str
    projectId: str
    rank: str
    createdAt: datetime
    updatedAt: datetime

# Epic Models
class EpicPayload(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    ownerId: Optional[str] = None
    targetRelease: Optional[str] = None
    status: Optional[str] = "To Do"

class EpicResponse(EpicPayload):
    id: str
    projectId: str
    type: str = "EPIC"
    completionPercentage: Optional[float] = 0
    createdAt: datetime
    updatedAt: datetime

# Issue Models (Story, Task, Bug, Subtask)
class ACEntry(BaseModel):
    id: str
    given: str
    when: str
    then: str

class StoryPayload(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    epicId: Optional[str] = None
    sprintId: Optional[str] = None
    asA: Optional[str] = None
    iWant: Optional[str] = None
    soThat: Optional[str] = None
    acceptanceCriteria: Optional[List[ACEntry]] = None
    priority: Optional[Literal["LOW", "MEDIUM", "HIGH"]] = None
    assigneeId: Optional[str] = None
    status: Optional[str] = None
    storyPoints: Optional[int] = None

class StoryResponse(StoryPayload):
    id: str
    projectId: str
    type: str = "STORY"
    createdAt: datetime
    updatedAt: datetime

class TaskPayload(BaseModel):
    epicId: Optional[str] = None
    sprintId: Optional[str] = None
    title: Optional[str] = None
    description: Optional[str] = None
    assigneeId: Optional[str] = None
    storyPoints: Optional[int] = None
    estimatedHours: Optional[float] = None
    actualHours: Optional[float] = None
    dueDate: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[Literal["LOW", "MEDIUM", "HIGH"]] = None

class TaskResponse(TaskPayload):
    id: str
    projectId: str
    type: str = "TASK"
    createdAt: datetime
    updatedAt: datetime

class BugPayload(BaseModel):
    title: str
    description: Optional[str] = None
    stepsToReproduce: Optional[str] = None
    expectedResult: Optional[str] = None
    actualResult: Optional[str] = None
    severity: Optional[str] = None
    priority: Optional[Literal["LOW", "MEDIUM", "HIGH"]] = None
    environment: Optional[str] = None
    browserOs: Optional[str] = None
    parentId: Optional[str] = None
    parentType: Optional[Literal['EPIC', 'STORY', 'TASK']] = None
    assigneeId: Optional[str] = None
    sprintId: Optional[str] = None
    epicId: Optional[str] = None
    status: Optional[str] = None

class UpdateBugPayload(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    stepsToReproduce: Optional[str] = None
    expectedResult: Optional[str] = None
    actualResult: Optional[str] = None
    severity: Optional[str] = None
    priority: Optional[Literal["LOW", "MEDIUM", "HIGH"]] = None
    environment: Optional[str] = None
    browserOs: Optional[str] = None
    parentId: Optional[str] = None
    parentType: Optional[Literal['EPIC', 'STORY', 'TASK']] = None
    assigneeId: Optional[str] = None
    sprintId: Optional[str] = None
    epicId: Optional[str] = None
    status: Optional[str] = None

class ParentRef(BaseModel):
    id: str
    title: str
    type: str

class BugResponse(BugPayload):
    id: str
    projectId: str
    type: str = "BUG"
    reporterId: Optional[str] = None
    parent: Optional[ParentRef] = None
    createdAt: datetime
    updatedAt: datetime

_ALLOWED_CHILD_TYPES: dict[str, set[str]] = {
    'stories': {'SUBTASK', 'TASK', 'BUG'},
    'tasks':   {'SUBTASK', 'BUG'},
    'bugs':    {'SUBTASK'},
}

class SubtaskPayload(BaseModel):
    parentType: Literal['stories', 'tasks', 'bugs']
    parentId: str
    title: str
    assigneeId: Optional[str] = None
    estimatedHours: Optional[float] = None
    status: Optional[str] = None
    childItemType: Literal['SUBTASK', 'TASK', 'BUG']
    dueDate: Optional[str] = None
    severity: Optional[str] = None

    @model_validator(mode='after')
    def check_child_type_for_parent(self) -> 'SubtaskPayload':
        allowed = _ALLOWED_CHILD_TYPES.get(self.parentType, set())
        if self.childItemType not in allowed:
            raise ValueError(
                f"'{self.childItemType}' is not allowed under '{self.parentType}'. "
                f"Allowed: {sorted(allowed)}"
            )
        return self

class SubtaskResponse(SubtaskPayload):
    id: str
    type: str = "SUBTASK"
    createdAt: datetime
    updatedAt: datetime

# Comment Models
class CommentPayload(BaseModel):
    body: str
    mentions: Optional[List[str]] = None

class CommentResponse(BaseModel):
    id: str
    parentId: str
    body: str
    authorId: str
    author: Optional[Dict[str, Any]] = None
    mentionedUserIds: Optional[List[str]] = None
    createdAt: datetime
    updatedAt: datetime

# Auth Models
class LoginPayload(BaseModel):
    email: str
    password: str

# User Models
class CreateUserPayload(BaseModel):
    firstName: str
    lastName: str
    email: str
    password: Optional[str] = None
    role: Optional[str] = None
    roles: Optional[List[str]] = None
    avatarUrl: Optional[str] = None

class UpdateRolesPayload(BaseModel):
    roles: List[str]

class UserResponse(BaseModel):
    id: str
    firstName: str
    lastName: str
    email: str
    roles: Optional[List[str]] = []
    status: Optional[str] = "Active"
    avatarUrl: Optional[str] = None
    lastActiveAt: Optional[datetime] = None
    createdAt: datetime
    updatedAt: datetime

