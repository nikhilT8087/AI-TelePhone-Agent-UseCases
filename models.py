from datetime import datetime, timezone
from enum import Enum
from typing import Optional
import uuid
from pydantic import BaseModel, Field


class CallStatus(str, Enum):
    INITIATED   = "initiated"
    RINGING     = "ringing"
    IN_PROGRESS = "in_progress"
    COMPLETED   = "completed"
    FAILED      = "failed"
    NO_ANSWER   = "no_answer"


class ScreeningResult(str, Enum):
    PASS       = "pass"
    FAIL       = "fail"
    INCOMPLETE = "incomplete"


class CallRecord(BaseModel):
    id:                   str = Field(default_factory=lambda: str(uuid.uuid4()))
    candidate_name:       str
    candidate_phone:      str
    job_role:             str = "Senior Backend Engineer"
    twilio_call_sid:      Optional[str] = None
    livekit_room:         Optional[str] = None
    status:               CallStatus = CallStatus.INITIATED
    screening_result:     Optional[ScreeningResult] = None
    transcript:           Optional[list[dict]] = None   # full conversation
    qa_pairs:             Optional[list[dict]] = None   # questions + answers only
    screening_questions:  Optional[list[str]] = None    # questions that were asked
    summary:              Optional[str] = None
    participant_identity: Optional[str] = None
    created_at:           datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at:         Optional[datetime] = None

    def to_mongo(self) -> dict:
        data = self.model_dump()
        data["_id"] = data.pop("id")
        return data

    @classmethod
    def from_mongo(cls, data: dict) -> "CallRecord":
        if data is None:
            return None
        data["id"] = str(data.pop("_id"))
        return cls(**data)
