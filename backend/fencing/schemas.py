from pydantic import BaseModel, Field, field_validator
from .enums import Verdict


class BoutInput(BaseModel):
    code: str = Field(pattern=r"^[A-Z0-9-]{3,20}$")
    division: str = Field(min_length=2, max_length=20)
    piste: str = Field(min_length=1, max_length=12)
    left_name: str = Field(min_length=1, max_length=50)
    right_name: str = Field(min_length=1, max_length=50)
    slot: str = Field(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")
    left_score: int = Field(ge=0, le=15)
    right_score: int = Field(ge=0, le=15)


class CallInput(BaseModel):
    touch: int = Field(ge=1, le=30)
    seat_code: str = Field(pattern=r"^[A-Z0-9-]{1,12}$")
    bout_second: int = Field(ge=0, le=540)
    verdict: Verdict
    measured_ms: int = Field(ge=-250, le=250)
    reference_ms: int | None = Field(default=None, ge=-250, le=250)


class AssignmentInput(BaseModel):
    seat: str = Field(pattern=r"^[A-Z0-9-]{1,12}$")


class BatchCaseRef(BaseModel):
    bout_code: str = Field(pattern=r"^[A-Z0-9-]{3,20}$")
    touch: int = Field(ge=1, le=30)


class BatchAssignmentInput(BaseModel):
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=64,
                                        pattern=r"^[A-Za-z0-9_-]{8,64}$")
    cases: list[BatchCaseRef] | None = Field(default=None, max_length=100)


class ResolutionInput(BaseModel):
    verdict: Verdict
    memo: str = Field(min_length=8, max_length=400)

    @field_validator("memo", mode="before")
    @classmethod
    def trim_memo(cls, value):
        return value.strip() if isinstance(value, str) else value
