"""Mission execution and proof verification schemas."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ParticipationLifecycleStatus(StrEnum):
    JOINED = "JOINED"
    IN_PROGRESS = "IN_PROGRESS"
    SUBMITTED = "SUBMITTED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class ProofStatus(StrEnum):
    SUBMITTED = "SUBMITTED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class ProofCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    description: str = Field(min_length=10, max_length=2000)
    evidence_urls: list[str] = Field(min_length=1, max_length=10)

    @field_validator("description")
    @classmethod
    def strip_description(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 10:
            raise ValueError("description must be at least 10 characters")
        return value

    @field_validator("evidence_urls")
    @classmethod
    def validate_evidence(cls, values: list[str]) -> list[str]:
        cleaned = []
        for value in values:
            value = value.strip()
            if not value.startswith("s3://") or len(value[5:].split("/", 1)) != 2:
                raise ValueError("evidence URLs must be private S3 object references")
            bucket, key = value[5:].split("/", 1)
            if not bucket or not key:
                raise ValueError("evidence URLs must be private S3 object references")
            cleaned.append(value)
        return cleaned


class ProofResponse(BaseModel):
    proof_id: str
    mission_id: str
    participation_id: str
    user_id: str
    description: str
    evidence_urls: list[str]
    submitted_at: str
    status: str
    reviewer_id: str | None = None
    reviewed_at: str | None = None
    rejection_reason: str | None = None


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: str = Field(description="APPROVE or REJECT")
    rejection_reason: str | None = Field(default=None, max_length=1000)
    review_notes: str | None = Field(default=None, max_length=1000)

    @field_validator("decision", mode="before")
    @classmethod
    def validate_decision(cls, value):
        if str(value).upper() not in {"APPROVE", "REJECT"}:
            raise ValueError("decision must be APPROVE or REJECT")
        return str(value).upper()


class ExecutionParticipationResponse(BaseModel):
    participation_id: str
    mission_id: str
    user_id: str
    organization_id: str
    status: str
    joined_at: str
    updated_at: str
    completed_at: str | None = None
