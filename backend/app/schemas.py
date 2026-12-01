import re
import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    HttpUrl,
    StringConstraints,
    field_validator,
    model_validator,
)


Username = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=3,
        max_length=32,
        pattern=r"^[a-zA-Z0-9_][a-zA-Z0-9_.-]*$",
    ),
]


class APIModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


def validate_password_strength(password: str) -> str:
    if len(password) < 12 or len(password) > 128:
        raise ValueError("Password must be between 12 and 128 characters.")
    if not re.search(r"[a-z]", password):
        raise ValueError("Password must include a lowercase letter.")
    if not re.search(r"[A-Z]", password):
        raise ValueError("Password must include an uppercase letter.")
    if not re.search(r"\d", password):
        raise ValueError("Password must include a number.")
    if not re.search(r"[^A-Za-z0-9]", password):
        raise ValueError("Password must include a symbol.")
    return password


class RegistrationRequest(APIModel):
    full_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
    username: Username
    email: EmailStr
    password: str
    confirm_password: str
    accept_terms: bool

    @field_validator("password")
    @classmethod
    def check_password(cls, value: str) -> str:
        return validate_password_strength(value)

    @model_validator(mode="after")
    def validate_registration(self):
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        if not self.accept_terms:
            raise ValueError("You must accept the Terms and Conditions.")
        return self


class RegistrationResponse(APIModel):
    message: str


class LoginRequest(APIModel):
    login: Annotated[str, Field(min_length=1, max_length=320)]
    password: Annotated[str, Field(min_length=1, max_length=128)]


class PasswordResetRequest(APIModel):
    email: EmailStr


class TokenRequest(APIModel):
    token: Annotated[str, Field(min_length=20, max_length=200)]


class PasswordChangeRequest(APIModel):
    current_password: Annotated[str, Field(min_length=1, max_length=128)]
    new_password: str

    @field_validator("new_password")
    @classmethod
    def check_password(cls, value: str) -> str:
        return validate_password_strength(value)


class PasswordResetConfirmRequest(TokenRequest):
    new_password: str

    @field_validator("new_password")
    @classmethod
    def check_password(cls, value: str) -> str:
        return validate_password_strength(value)


class UserProfileUpdate(APIModel):
    username: Username | None = None
    full_name: Annotated[
        str | None,
        StringConstraints(strip_whitespace=True, min_length=2, max_length=120),
    ] = None
    biography: Annotated[str | None, Field(max_length=500)] = None
    country: Annotated[str | None, Field(max_length=80)] = None
    profile_picture_url: HttpUrl | None = None
    website: HttpUrl | None = None
    github_url: HttpUrl | None = None
    linkedin_url: HttpUrl | None = None


class UserResponse(APIModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    username: str
    email: EmailStr
    full_name: str
    profile_picture_url: str | None
    biography: str | None
    country: str | None
    website: str | None
    github_url: str | None
    linkedin_url: str | None
    email_verified: bool
    status: str
    created_at: datetime
    last_login_at: datetime | None


class CtfdTeamOption(APIModel):
    id: uuid.UUID
    label: str
    role: str


class CtfdTeamsResponse(APIModel):
    teams: list[CtfdTeamOption]
    selected_team_id: uuid.UUID | None
    personal_selected: bool


class CtfdChallengeSummary(APIModel):
    id: int
    name: str
    category: str
    value: int
    type: str
    solves: int | None
    solved_by_me: bool
    tags: list[str]
    difficulty: str | None


class CtfdChallengeHint(APIModel):
    id: int
    title: str
    cost: int
    content: str | None = None


class CtfdChallengeFile(APIModel):
    index: int
    name: str


class CtfdChallengeDetail(CtfdChallengeSummary):
    description: str
    files: list[CtfdChallengeFile]
    hints: list[CtfdChallengeHint]
    attempts: int | None = None


class CtfdChallengePage(APIModel):
    items: list[CtfdChallengeSummary]
    page: int
    per_page: int
    total: int
    pages: int
    categories: list[str]
    difficulties: list[str]


class CtfdAttemptRequest(APIModel):
    challenge_id: int = Field(gt=0)
    submission: str = Field(min_length=1, max_length=4096)

    @field_validator("submission")
    @classmethod
    def submission_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Submission must not be blank.")
        return value


class CtfdAttemptResponse(APIModel):
    status: Literal[
        "correct",
        "incorrect",
        "already_solved",
        "ratelimited",
        "paused",
        "partial",
        "unknown",
    ]


class CtfdHintResponse(APIModel):
    id: int
    title: str
    cost: int
    content: str


class CtfdHandoffRequest(APIModel):
    team_id: uuid.UUID | None = None


class CtfdHandoffResponse(APIModel):
    post_url: str
    token: str
    expires_at: datetime


class CtfdConsumeRequest(APIModel):
    token: Annotated[str, Field(min_length=40, max_length=200)]


class CtfdConsumedIdentity(APIModel):
    subject: Annotated[int, Field(gt=0)]
    name: Username
    email: EmailStr
    team_subject: Annotated[int, Field(gt=0)]
    team_name: Annotated[str, Field(min_length=1, max_length=128)]
    is_captain: bool


class CtfdLinkRequest(APIModel):
    ctfd_subject: Annotated[int, Field(gt=0)]
    ctfd_user_id: Annotated[int, Field(gt=0)]
    ctfd_team_subject: Annotated[int, Field(gt=0)]
    ctfd_team_id: Annotated[int, Field(gt=0)]


class CtfdStatusRequest(APIModel):
    ctfd_subject: Annotated[int, Field(gt=0)]
    ctfd_user_id: Annotated[int, Field(gt=0)]
    ctfd_team_id: Annotated[int, Field(gt=0)]


class CtfdStatusResponse(APIModel):
    active: bool
    captain_id: Annotated[int | None, Field(gt=0)] = None


class OrganizationCreate(APIModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
    slug: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=3,
            max_length=80,
            pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
        ),
    ]
    description: Annotated[str, Field(max_length=2000)] = ""
    logo_url: HttpUrl | None = None
    website: HttpUrl | None = None
    organization_type: Annotated[str, Field(min_length=2, max_length=40)] = "other"
    country: Annotated[str | None, Field(max_length=80)] = None
    contact_email: EmailStr | None = None
    visibility: Literal["public", "private"] = "private"


class OrganizationResponse(APIModel):
    id: uuid.UUID
    name: str
    slug: str
    role: str
    description: str = ""
    logo_url: str | None = None
    website: str | None = None
    organization_type: str = "other"
    country: str | None = None
    contact_email: str | None = None
    visibility: str = "private"
    status: str = "active"


class OrganizationUpdate(APIModel):
    name: Annotated[str | None, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)] = None
    description: Annotated[str | None, Field(max_length=2000)] = None
    logo_url: HttpUrl | None = None
    website: HttpUrl | None = None
    organization_type: Annotated[str | None, Field(min_length=2, max_length=40)] = None
    country: Annotated[str | None, Field(max_length=80)] = None
    contact_email: EmailStr | None = None
    visibility: Literal["public", "private"] | None = None

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "OrganizationUpdate":
        for field in ("name", "description", "organization_type", "visibility"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null.")
        return self


class OrganizationInviteCreate(APIModel):
    email_or_username: Annotated[str, Field(min_length=3, max_length=320)]
    role: Literal["admin", "event_manager", "challenge_author", "member"]


class InvitationTokenRequest(APIModel):
    token: Annotated[str, Field(min_length=32, max_length=200)]


class MembershipUpdate(APIModel):
    status: Literal["active", "suspended", "removed"] | None = None
    role: Literal["admin", "event_manager", "challenge_author", "member"] | None = None

    @model_validator(mode="after")
    def reject_null_changes(self) -> "MembershipUpdate":
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Membership changes cannot be null.")
        return self


class OrganizationJoinDecision(APIModel):
    status: Literal["approved", "rejected"]


class TeamCreate(APIModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
    slug: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=3,
            max_length=80,
            pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
        ),
    ]
    description: Annotated[str, Field(max_length=2000)] = ""
    logo_url: HttpUrl | None = None
    visibility: Literal["public", "private"] = "private"
    max_members: Annotated[int, Field(ge=2, le=500)] = 50


class TeamUpdate(APIModel):
    name: Annotated[str | None, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)] = None
    description: Annotated[str | None, Field(max_length=2000)] = None
    logo_url: HttpUrl | None = None
    visibility: Literal["public", "private"] | None = None
    max_members: Annotated[int | None, Field(ge=2, le=500)] = None

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "TeamUpdate":
        for field in ("name", "description", "visibility", "max_members"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null.")
        return self


class TeamInviteCreate(APIModel):
    email_or_username: Annotated[str, Field(min_length=3, max_length=320)]


class TeamMembershipUpdate(APIModel):
    status: Literal["active", "suspended", "removed"] | None = None
    role: Literal["captain", "member"] | None = None

    @model_validator(mode="after")
    def reject_null_changes(self) -> "TeamMembershipUpdate":
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Membership changes cannot be null.")
        return self


class LearningPathResponse(APIModel):
    id: uuid.UUID
    slug: str
    title: str
    description: str
    category: str
    difficulty: str
    thumbnail: str | None


class LearningEnrollmentResponse(APIModel):
    id: uuid.UUID
    path: LearningPathResponse
    progress_percent: int
    completed_modules: int
    total_modules: int
    completed: bool
    last_accessed_at: datetime | None
    created_at: datetime


class LearningProgressUpdate(APIModel):
    completed: bool


class ActivityResponse(APIModel):
    id: uuid.UUID
    event_type: str
    description: str
    created_at: datetime


class NotificationResponse(APIModel):
    id: uuid.UUID
    title: str
    message: str
    read_at: datetime | None
    created_at: datetime


class PaginatedActivityResponse(APIModel):
    items: list[ActivityResponse]
    total: int
    page: int
    page_size: int


class PaginatedNotificationResponse(APIModel):
    items: list[NotificationResponse]
    total: int
    unread_count: int
    page: int
    page_size: int
