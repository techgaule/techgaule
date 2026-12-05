import uuid
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from app.schemas import APIModel


Slug = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=2,
        max_length=80,
        pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
    ),
]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
TextList = list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]]
Markdown = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50000)]


class LabCheckpointInput(APIModel):
    id: uuid.UUID | None = None
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)]
    is_required: bool = True
    answer: Annotated[str | None, Field(min_length=1, max_length=1000)] = None


class LabVersionInput(APIModel):
    category_slug: Slug
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    summary: ShortText
    description_markdown: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=12000)]
    learning_objectives: Annotated[TextList, Field(min_length=1, max_length=20)]
    required_knowledge: TextList = Field(default_factory=list, max_length=20)
    instructions_markdown: Markdown
    difficulty: Literal["beginner", "easy", "medium", "hard"]
    estimated_minutes: Annotated[int, Field(ge=1, le=10080)]
    prerequisites: Annotated[list[uuid.UUID], Field(max_length=20)] = Field(default_factory=list)
    checkpoints: Annotated[list[LabCheckpointInput], Field(min_length=1, max_length=30)]


class LabCreateInput(LabVersionInput):
    slug: Slug


class LabSubmissionInput(APIModel):
    checkpoint_id: uuid.UUID
    answer: Annotated[str, Field(min_length=1, max_length=1000)]


class LabCategoryInput(APIModel):
    slug: Slug
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    description: Annotated[str, Field(max_length=500)] = ""
    is_active: bool = True


class LabAuthorGrantInput(APIModel):
    username: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=3,
            max_length=32,
            pattern=r"^[a-zA-Z0-9_][a-zA-Z0-9_.-]*$",
        ),
    ]
