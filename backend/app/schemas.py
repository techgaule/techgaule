import re
import uuid
from datetime import datetime
from enum import Enum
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
            raise ValueError("You must accept the Terms of Service.")
        return self


class RegistrationResponse(APIModel):
    message: str


class LoginRequest(APIModel):
    login: Annotated[str, Field(min_length=1, max_length=320)]
    password: Annotated[str, Field(min_length=1, max_length=128)]


class GoogleSignInRequest(APIModel):
    credential: Annotated[str, Field(min_length=20, max_length=8192)]
    accept_terms: bool = False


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
    submission: str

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


ChallengeCategory = Literal[
    "Web Security",
    "Digital Forensics",
    "Cryptography",
    "Reverse Engineering",
    "Binary Exploitation",
    "Network Security",
    "OSINT",
    "Linux and System Security",
    "Miscellaneous",
]
ChallengeDifficulty = Literal["beginner", "easy", "intermediate", "advanced", "expert"]


def _validate_challenge_flag(value: str) -> str:
    value = value.strip()
    if not re.fullmatch(r"TechGaule\{[^{}\r\n]+\}", value):
        raise ValueError("Flag must match the TechGaule{...} format.")
    return value


def is_valid_challenge_flag(value: str) -> bool:
    return re.fullmatch(r"TechGaule\{[^{}\r\n]+\}", value) is not None


class ChallengeDraftCreate(APIModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=80)]
    short_description: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)
    ]
    category: ChallengeCategory
    difficulty: ChallengeDifficulty
    description_markdown: Annotated[str, Field(min_length=10, max_length=20000)]
    learning_objectives: list[
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=160)]
    ] = Field(min_length=1, max_length=8)
    prerequisites: list[
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=160)]
    ] = Field(default_factory=list, max_length=8)
    challenge_type: Literal["standard"] = "standard"
    point_value: Annotated[int, Field(ge=1, le=100000)]
    flag: Annotated[str, Field(min_length=1, max_length=512)]
    walkthrough_markdown: Annotated[str, Field(min_length=10, max_length=20000)]

    @field_validator("flag")
    @classmethod
    def validate_flag(cls, value: str) -> str:
        return _validate_challenge_flag(value)


class ChallengeDraftUpdate(APIModel):
    title: Annotated[
        str | None, StringConstraints(strip_whitespace=True, min_length=3, max_length=80)
    ] = None
    short_description: Annotated[
        str | None, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)
    ] = None
    category: ChallengeCategory | None = None
    difficulty: ChallengeDifficulty | None = None
    description_markdown: Annotated[str | None, Field(min_length=10, max_length=20000)] = None
    learning_objectives: list[
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=160)]
    ] | None = Field(default=None, min_length=1, max_length=8)
    prerequisites: list[
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=160)]
    ] | None = Field(default=None, max_length=8)
    challenge_type: Literal["standard"] | None = None
    point_value: Annotated[int | None, Field(ge=1, le=100000)] = None
    flag: Annotated[str | None, Field(min_length=1, max_length=512)] = None
    walkthrough_markdown: Annotated[str | None, Field(min_length=10, max_length=20000)] = None

    @field_validator("flag")
    @classmethod
    def validate_flag(cls, value: str | None) -> str | None:
        return _validate_challenge_flag(value) if value is not None else value

    @model_validator(mode="after")
    def reject_null_changes(self):
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null.")
        if not self.model_fields_set:
            raise ValueError("At least one challenge field is required.")
        return self


class ChallengeReviewCreate(APIModel):
    decision: Literal["requested_changes", "approved", "rejected"]
    comment: Annotated[str, Field(max_length=4000)] = ""

    @field_validator("comment")
    @classmethod
    def normalize_comment(cls, value: str) -> str:
        return value.strip()

    @model_validator(mode="after")
    def require_comment_for_changes(self):
        if self.decision in {"requested_changes", "rejected"} and not self.comment:
            raise ValueError("A reviewer comment is required for requested changes or rejection.")
        return self


class ChallengeReviewResponse(APIModel):
    id: uuid.UUID
    reviewer_id: uuid.UUID
    decision: Literal["requested_changes", "approved", "rejected"]
    comment: str
    created_at: datetime


class ChallengePublishAttemptResponse(APIModel):
    id: uuid.UUID
    actor_user_id: uuid.UUID
    attempt_number: int
    outcome: Literal["in_progress", "published", "failed", "outcome_unknown"]
    error_code: str | None
    ctfd_challenge_id: int | None
    created_at: datetime
    completed_at: datetime | None


class ChallengeAuditEventResponse(APIModel):
    id: uuid.UUID
    actor_user_id: uuid.UUID | None
    event_type: str
    created_at: datetime


class ChallengeDraftAttachmentResponse(APIModel):
    id: uuid.UUID
    original_filename: str
    media_type: str
    size_bytes: int
    sha256: str
    created_at: datetime


class ChallengeDraftResponse(APIModel):
    id: uuid.UUID
    title: str
    short_description: str
    category: str
    difficulty: str
    description_markdown: str
    description_html: str
    walkthrough_markdown: str
    learning_objectives: list[str]
    prerequisites: list[str]
    challenge_type: str
    point_value: int
    author_id: uuid.UUID
    reviewer_id: uuid.UUID | None
    status: Literal[
        "draft",
        "in_review",
        "changes_requested",
        "approved",
        "rejected",
        "publishing",
        "publishing_failed",
        "reconciliation_required",
        "published",
        "archived",
    ]
    publish_status: Literal["not_started", "pending", "failed", "published"]
    publish_error_code: str | None
    has_flag: bool
    ctfd_challenge_id: int | None
    created_at: datetime
    updated_at: datetime
    published_at: datetime | None
    can_edit: bool
    can_review: bool
    can_publish: bool
    can_retry_publish: bool
    can_recover_publish: bool
    can_reconcile_publish: bool
    publish_attempts: list[ChallengePublishAttemptResponse]
    audit_events: list[ChallengeAuditEventResponse]
    reviews: list[ChallengeReviewResponse]
    attachments: list[ChallengeDraftAttachmentResponse]


class ChallengeAdminSummary(APIModel):
    drafts: int
    pending_reviews: int
    approved: int
    rejected: int
    publishing: int
    published: int
    publishing_failures: int
    reconciliation_required: int
    archived: int


class ChallengeAdminListResponse(APIModel):
    items: list[ChallengeDraftResponse]
    total: int
    page: int
    page_size: int


class CtfdChallengeVerification(APIModel):
    ctfd_challenge_id: int
    state: Literal["visible", "hidden", "locked"]
    verified_at: datetime
    title: str
    category: str
    point_value: int


class ChallengePublishReconciliation(APIModel):
    ctfd_challenge_id: Annotated[int, Field(gt=0)]
    confirm_unique_match: Literal[True]


class ChallengeCapabilities(APIModel):
    can_author: bool
    can_review: bool
    can_publish: bool


class CtfdStatisticsStatus(str, Enum):
    AVAILABLE = "available"
    STALE = "stale"
    UNAVAILABLE = "unavailable"


class CtfdCategoryCount(APIModel):
    category: str
    count: int = Field(ge=0)


class CtfdCategoryProgress(APIModel):
    category: str
    solved: int = Field(ge=0)
    available: int = Field(ge=0)


class CtfdRecentSolve(APIModel):
    challenge_name: str
    category: str
    solved_at: datetime


class CtfdPersonalStatistics(APIModel):
    score: int = Field(ge=0)
    rank: int | None = Field(default=None, ge=1)
    solved_challenges: int = Field(ge=0)
    submission_count: int = Field(ge=0)
    successful_submissions: int = Field(ge=0)
    available_challenges: int = Field(ge=0)
    category_progress: list[CtfdCategoryProgress]
    recent_solves: list[CtfdRecentSolve]


class CtfdWalkthroughResponse(APIModel):
    challenge_id: int = Field(gt=0)
    markdown: str = Field(min_length=1, max_length=20000)


class CtfdPersonalStatisticsResponse(APIModel):
    status: CtfdStatisticsStatus
    fetched_at: datetime | None
    message: str | None
    statistics: CtfdPersonalStatistics | None


class CtfdMostSolvedChallenge(APIModel):
    challenge_name: str
    category: str
    solves: int = Field(ge=0)


class CtfdAggregateStatistics(APIModel):
    published_challenges: int = Field(ge=0)
    total_submissions: int = Field(ge=0)
    total_solves: int = Field(ge=0)
    category_distribution: list[CtfdCategoryCount]
    difficulty_distribution: list[CtfdCategoryCount]
    difficulty_metadata_available: bool
    most_solved_challenges: list[CtfdMostSolvedChallenge]
    recent_solve_activity_available: bool


class CtfdAggregateStatisticsResponse(APIModel):
    status: CtfdStatisticsStatus
    fetched_at: datetime | None
    message: str | None
    statistics: CtfdAggregateStatistics | None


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
