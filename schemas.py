
from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class InitiateCallRequest(BaseModel):
    candidate_name:  str
    candidate_phone: str
    job_role:        Optional[str] = None


class CallResponse(BaseModel):
    call_id:              str
    status:               str
    room:                 Optional[str] = None
    screening_result:     Optional[str] = None
    transcript:           Optional[list] = None
    qa_pairs:             Optional[list] = None
    screening_questions:  Optional[list] = None
    summary:              Optional[str] = None
    participant_identity: Optional[str] = None
    created_at:           Optional[datetime] = None
    completed_at:         Optional[datetime] = None


class QAPair(BaseModel):
    question_number: int
    question: str
    answer: Optional[str] = None  # None if candidate didn't answer this question


class CandidateScreeningResponse(BaseModel):
    call_id:              str
    candidate_name:       Optional[str] = None
    candidate_phone:      Optional[str] = None
    job_role:             Optional[str] = None
    status:               str
    screening_result:     Optional[str] = None
    mapped_qa:            list[QAPair]          # ← questions + answers mapped
    transcript:           Optional[list] = None  # raw transcript if needed
    participant_identity: Optional[str] = None
    created_at:           Optional[datetime] = None
    completed_at:         Optional[datetime] = None
