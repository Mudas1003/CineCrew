from typing import TypedDict, Literal
from pydantic import BaseModel, Field


# EXISTING PRODUCTION SCHEMAS

class ProductionRequest(BaseModel):

    title: str = Field(min_length=1, max_length=200)
    genre: str = Field(min_length=1, max_length=100)
    story: str = Field(min_length=1, max_length=5000)
    budget: float = Field(default=0, ge=0)


class ProductionState(TypedDict, total=False):

    title: str
    genre: str
    story: str
    budget: float

    screenplay: str
    direction: str
    cinematography: str
    production: str

    needs_revision: bool
    revision_count: int
    feedback: str


# NEW PRODUCTION SCHEMAS

Department = Literal[
    "screenwriter",
    "director",
    "cinematographer",
    "producer"
]


class CreateProjectRequest(BaseModel):

    title: str = Field(
        min_length=1,
        max_length=200
    )

    genre: str = Field(
        min_length=1,
        max_length=100
    )

    story: str = Field(
        min_length=1,
        max_length=20000
    )

    budget: float = Field(
        default=0,
        ge=0
    )

    runtime: int = Field(
        default=15,
        ge=1,
        le=300
    )

    production_type: Literal[
        "Short Film",
        "Feature Film",
        "Mini Series",
        "Web Series",
        "Documentary",
        "Music Video",
        "Advertisement"
    ] = "Short Film"

    screenplay_language: str = Field(
        default="English",
        min_length=1,
        max_length=100
    )

    dialogue_language: str = Field(
        default="Hindi",
        min_length=1,
        max_length=100
    )

    creative_instructions: str = Field(
        default="",
        max_length=10000
    )


class DepartmentApprovalRequest(BaseModel):

    department: Department

    version: int = Field(
        ge=1
    )


class DepartmentRevisionRequest(BaseModel):

    department: Department

    feedback: str = Field(
        min_length=1,
        max_length=10000
    )


class SceneRevisionRequest(BaseModel):

    feedback: str = Field(
        min_length=1,
        max_length=10000
    )


class SceneUpdateRequest(BaseModel):

    heading: str = Field(
        min_length=1,
        max_length=500
    )

    content: str = Field(
        min_length=1,
        max_length=50000
    )

    estimated_duration: float = Field(
        default=0,
        ge=0
    )

class ScreenplayBlock(BaseModel):

    type: Literal[
        "action",
        "character",
        "dialogue",
        "parenthetical",
        "camera",
        "transition"
    ]

    text: str = Field(
        min_length=1,
        max_length=10000
    )


class ManualSceneEditRequest(BaseModel):

    heading: str = Field(
        min_length=1,
        max_length=500
    )

    blocks: list[ScreenplayBlock] = Field(
        min_length=1,
        max_length=500
    )

    continuity_summary: str = Field(
        min_length=1,
        max_length=10000
    )

    estimated_duration: float = Field(
        gt=0,
        le=18000
    )

    expected_version: int = Field(
        ge=1
    )

    feedback: str = Field(
        default="Manual screenplay edit",
        max_length=10000
    )


class RestoreSceneRequest(BaseModel):

    version: int = Field(
        ge=1
    )

    expected_version: int = Field(
        ge=1
    )