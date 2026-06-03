import uuid
import logging
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from database import get_calls_collection
from models import CallRecord, CallStatus
from app.services.twilio_service import initiate_outbound_call
from app.services.livekit_service import create_room
from config import settings
from schemas import CallResponse , InitiateCallRequest , CandidateScreeningResponse , QAPair



from fastapi import APIRouter, Depends, HTTPException
from datetime import datetime

from app.auth.dependencies import get_authorized_user

MODULE = "Employee Evaluation"


logger = logging.getLogger("calls-router")
router = APIRouter(tags=["calls"])


# ── 1. STATIC GET ROUTES FIRST ────────────────────────────────────────────────

@router.api_route("/twiml", methods=["GET", "POST"])
async def twiml_connect(request: Request):
    """Twilio fetches this when candidate answers — bridges audio into LiveKit."""
    room = request.query_params.get("room")
    if not room:
        form = await request.form()
        room = form.get("room")
    if not room:
        logger.error("TwiML called without room parameter")
        return Response(content="Missing room", status_code=400)

    sip_uri = f"sip:{room}@{settings.LIVEKIT_SIP_URI}"
    logger.info(f"TwiML: room={room} → {sip_uri}")

    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Dial>
        <Sip>{sip_uri}</Sip>
    </Dial>
</Response>"""
    return Response(content=twiml, media_type="application/xml")

# ── 2. POST ROUTES ────────────────────────────────────────────────────────────

@router.post("/initiate", response_model=CallResponse)
async def initiate_call(
    body: InitiateCallRequest,
    current_user: dict = Depends(get_authorized_user("add", MODULE))  # ← add this
):
    """Initiate an outbound screening call."""
    col       = get_calls_collection()
    call_id   = str(uuid.uuid4())
    room_name = f"screening-{call_id}"

    # 1. Save to DB
    record = CallRecord(
        id=call_id,
        candidate_name=body.candidate_name,
        candidate_phone=body.candidate_phone,
        job_role=body.job_role or "Senior Backend Engineer",
        livekit_room=room_name,
        status=CallStatus.INITIATED,
        created_by=current_user.get("id"),   # ← optionally track who initiated
    )
    await col.insert_one(record.to_mongo())
    logger.info(f"Record created: {call_id}")

    # 2. Create LiveKit room (triggers worker dispatch)
    await create_room(room_name, call_id)
    logger.info(f"LiveKit room created: {room_name}")

    # 3. Dial candidate via Twilio
    twilio_sid = initiate_outbound_call(body.candidate_phone, room_name)
    logger.info(f"Twilio dialing: {twilio_sid}")

    # 4. Update record
    await col.update_one(
        {"_id": call_id},
        {"$set": {
            "twilio_call_sid": twilio_sid,
            "status":          CallStatus.RINGING,
        }}
    )

    return CallResponse(
        call_id=call_id,
        status=CallStatus.RINGING,
        room=room_name,
        created_at=record.created_at,
    )

@router.post("/twilio-webhook")
async def twilio_status_webhook(request: Request):
    """Receive Twilio call status updates."""
    col  = get_calls_collection()
    form = await request.form()
    sid    = form.get("CallSid")
    status = form.get("CallStatus")

    logger.info(f"Twilio webhook → SID={sid} status={status}")

    if not sid:
        return {"ok": True}

    status_map = {
        "initiated":   CallStatus.INITIATED,
        "ringing":     CallStatus.RINGING,
        "in-progress": CallStatus.IN_PROGRESS,
        "completed":   CallStatus.COMPLETED,
        "failed":      CallStatus.FAILED,
        "no-answer":   CallStatus.NO_ANSWER,
    }

    if status not in status_map:
        logger.warning(f"Unknown Twilio status: {status}")
        return {"ok": True}

    update = {"status": status_map[status]}
    if status == "completed":
        update["completed_at"] = datetime.now(timezone.utc)

    result = await col.update_one(
        {"twilio_call_sid": sid},
        {"$set": update}
    )

    if result.matched_count == 0:
        logger.warning(f"No DB record for SID: {sid}")

    return {"ok": True}


# ── 3. DYNAMIC ROUTE ALWAYS LAST ──────────────────────────────────────────────

@router.get("/{call_id}", response_model=CallResponse)
async def get_call(
    call_id: str,
    current_user: dict = Depends(get_authorized_user("view", MODULE))  # ← added
):
    """Get a single call record by ID."""
    col = get_calls_collection()
    doc = await col.find_one({"_id": call_id})
    if not doc:
        raise HTTPException(404, "Call not found")
    return CallResponse(
        call_id=str(doc["_id"]),
        status=doc["status"],
        room=doc.get("livekit_room"),
        screening_result=doc.get("screening_result"),
        transcript=doc.get("transcript"),
        qa_pairs=doc.get("qa_pairs"),
        screening_questions=doc.get("screening_questions"),
        summary=doc.get("summary"),
        participant_identity=doc.get("participant_identity"),
        created_at=doc.get("created_at"),
        completed_at=doc.get("completed_at"),
    )

@router.get("/by-phone/{phone_number}", response_model=CandidateScreeningResponse)
async def get_call_by_phone(
    phone_number: str,
    current_user: dict = Depends(get_authorized_user("view", MODULE))  # ← "view" for GET
):
    """Get the latest screening call record for a candidate by phone number."""
    col = get_calls_collection()
    
    # Normalize phone number - handle with/without + prefix
    normalized = phone_number if phone_number.startswith("+") else f"+{phone_number}"
    
    doc = await col.find_one(
        {"candidate_phone": normalized},
        sort=[("created_at", -1)]  # latest call first
    )
    if not doc:
        raise HTTPException(404, f"No call record found for phone: {phone_number}")
    
    # Map screening_questions → candidate answers positionally
    screening_questions = doc.get("screening_questions") or []
    transcript = doc.get("transcript") or []
    
    candidate_answers = [
        msg["content"]
        for msg in transcript
        if msg.get("role") == "candidate"
    ]
    
    mapped_qa = [
        QAPair(
            question_number=i + 1,
            question=q,
            answer=candidate_answers[i] if i < len(candidate_answers) else None,
        )
        for i, q in enumerate(screening_questions)
    ]
    
    return CandidateScreeningResponse(
        call_id=str(doc["_id"]),
        candidate_name=doc.get("candidate_name"),
        candidate_phone=doc.get("candidate_phone"),
        job_role=doc.get("job_role"),
        status=doc["status"],
        screening_result=doc.get("screening_result"),
        mapped_qa=mapped_qa,
        transcript=transcript,
        participant_identity=doc.get("participant_identity"),
        created_at=doc.get("created_at"),
        completed_at=doc.get("completed_at"),
    )


