import asyncio
import logging
import os
from datetime import datetime, timezone

from dotenv import load_dotenv

from config import settings

from livekit import rtc

from livekit.agents import (
    Agent,
    AgentSession,
    AutoSubscribe,
    JobContext,
    JobProcess,
    WorkerOptions,
    cli,
)

from livekit.plugins import silero
from livekit.plugins import groq
from livekit.plugins import deepgram
from livekit.plugins import cartesia

from motor.motor_asyncio import AsyncIOMotorClient

from prompts import build_system_prompt

load_dotenv()

# ─────────────────────────────────────────────────────────────
# Logging
# ─────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(name)s %(message)s",
)

logger = logging.getLogger("screening-agent")

# ─────────────────────────────────────────────────────────────
# ENV VALIDATION
# ─────────────────────────────────────────────────────────────

REQUIRED_ENV = [
    "LIVEKIT_URL",
    "LIVEKIT_API_KEY",
    "LIVEKIT_API_SECRET",
    "DEEPGRAM_API_KEY",
    "CARTESIA_API_KEY",
    "GROQ_API_KEY",
]

for key in REQUIRED_ENV:
    if not os.getenv(key):
        raise RuntimeError(f"Missing required env variable: {key}")

# ─────────────────────────────────────────────────────────────
# Mongo
# ─────────────────────────────────────────────────────────────

mongo_client = AsyncIOMotorClient(
    os.getenv("MONGODB_URL", "mongodb://localhost:27017")
)

db = mongo_client[os.getenv("MONGODB_DB_NAME", "voice_agent")]

calls_collection = db["call_records"]

# ─────────────────────────────────────────────────────────────
# PREWARM
# ─────────────────────────────────────────────────────────────

def prewarm(proc: JobProcess):
    logger.info("Loading Silero VAD...")
    proc.userdata["vad"] = silero.VAD.load()
    logger.info("Silero VAD loaded")

# ─────────────────────────────────────────────────────────────
# Agent
# ─────────────────────────────────────────────────────────────

class ScreeningAgent(Agent):

    def __init__(self, job_role: str):
        super().__init__(instructions=build_system_prompt(job_role))
        self.job_role = job_role

    async def on_enter(self):

        greeting = (
            "Hello! I'm an AI recruiter calling from "
            "the Prometteur hiring team. "
            f"I have a few quick screening questions "
            f"for the {self.job_role} role. "
            "Is now a good time?"
        )

        logger.info("Sending greeting")

        try:
            await self.session.say(greeting, allow_interruptions=True)
        except Exception:
            logger.exception("Greeting failed")

# ─────────────────────────────────────────────────────────────
# Transcript builder  (runs ONCE at end-of-call)
# ─────────────────────────────────────────────────────────────

def build_transcript_and_qa(session: AgentSession):
    """
    Walk session.history.messages (the live ChatContext that the LLM
    used) and produce:
      - transcript : [{role, content, timestamp}]   interleaved
      - qa_pairs   : [{question_number, question, answer}]
    
    Role mapping:
      "assistant"  -> "agent"
      "user"       -> "candidate"
      "system"     -> skipped
    """

    transcript = []
    qa_pairs = []
    current_q = None
    q_counter = 0
    now = datetime.now(timezone.utc).isoformat()

    try:
        # livekit-agents 1.x:  session.history  returns a ChatContext
        # whose .messages is a list of ChatMessage objects with
        # .role (str) and .content (str | list)
        messages = session.history.messages()
    except AttributeError:
        logger.warning(
            "session.history unavailable — transcript will be empty"
        )
        return transcript, qa_pairs

    for msg in messages:

        role_raw = getattr(msg, "role", "")

        # Skip system / tool messages
        if role_raw not in ("assistant", "user"):
            continue

        role = "agent" if role_raw == "assistant" else "candidate"

        # Extract plain text from content (str or list of content parts)
        content = getattr(msg, "content", "") or ""
        if isinstance(content, list):
            content = " ".join(
                (
                    p.text
                    if hasattr(p, "text")
                    else str(p)
                )
                for p in content
                if p
            )
        content = str(content).strip()

        if not content:
            continue

        # Timestamps are not stored per-message in ChatContext,
        # so we mark them as the call's completion time.
        # If you need per-turn times, keep the real-time capture
        # approach from the previous version alongside this one.
        entry = {
            "role": role,
            "content": content,
            "timestamp": now,
        }

        transcript.append(entry)
        logger.info(f"[{role}] {content}")

        # ── QA tracking ──────────────────────────────────────
        if role == "agent" and "?" in content:
            q_counter += 1
            current_q = {
                "question_number": q_counter,
                "question": content,
                "answer": None,
            }
            qa_pairs.append(current_q)

        elif role == "candidate" and current_q is not None:
            # Append to the answer (candidate may reply in fragments)
            if current_q["answer"] is None:
                current_q["answer"] = content
            else:
                current_q["answer"] += " " + content

    return transcript, qa_pairs

# ─────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────

def is_sip_room(room_name: str) -> bool:
    return "_+" in room_name


async def resolve_call_id(room_name: str):

    if not is_sip_room(room_name):
        return room_name.replace("screening-", "", 1)

    doc = await calls_collection.find_one(
        {"status": {"$in": ["initiated", "ringing", "in_progress"]}},
        sort=[("created_at", -1)],
    )

    if not doc:
        return None

    return str(doc["_id"])

# ─────────────────────────────────────────────────────────────
# Save Transcript
# ─────────────────────────────────────────────────────────────

async def save_transcript(
    call_id: str,
    session: AgentSession,
    participant_identity: str,
):
    transcript, qa_pairs = build_transcript_and_qa(session)

    logger.info(
        f"Saving transcript: {len(transcript)} turns, "
        f"{len(qa_pairs)} QA pairs"
    )

    try:
        await calls_collection.update_one(
            {"_id": call_id},
            {
                "$set": {
                    "status": "completed" if transcript else "failed",
                    "participant_identity": participant_identity,
                    "transcript": transcript,
                    "qa_pairs": qa_pairs,
                    "screening_questions": [
                        q["question"] for q in qa_pairs
                    ],
                    "completed_at": datetime.now(timezone.utc),
                }
            },
        )
        logger.info(f"Transcript saved for {call_id}")

    except Exception:
        logger.exception("Failed to save transcript")

# ─────────────────────────────────────────────────────────────
# ENTRYPOINT
# ─────────────────────────────────────────────────────────────

async def entrypoint(ctx: JobContext):

    logger.info(f"Job received -> room={ctx.room.name}")

    call_id = await resolve_call_id(ctx.room.name)

    if not call_id:
        logger.error("Unable to resolve call_id")
        return

    job_role = "Senior Backend Engineer"

    await ctx.connect(auto_subscribe=AutoSubscribe.AUDIO_ONLY)
    logger.info("Connected to LiveKit room")

    participant_event = asyncio.Event()
    disconnect_event = asyncio.Event()
    participant_ref = {"participant": None}

    # Existing participants
    for participant in ctx.room.remote_participants.values():
        participant_ref["participant"] = participant
        participant_event.set()
        logger.info(f"Existing participant: {participant.identity}")
        break

    @ctx.room.on("participant_connected")
    def on_participant_connected(participant: rtc.RemoteParticipant):
        participant_ref["participant"] = participant
        logger.info(f"Participant connected: {participant.identity}")
        participant_event.set()

    @ctx.room.on("disconnected")
    def on_disconnected(*args):
        logger.info("Room disconnected")
        disconnect_event.set()

    try:
        await asyncio.wait_for(participant_event.wait(), timeout=60)
    except asyncio.TimeoutError:
        logger.error("Participant connection timeout")
        return

    participant = participant_ref["participant"]
    logger.info(f"Participant confirmed: {participant.identity}")

    # ─────────────────────────────────────────
    # Agent + Session
    # ─────────────────────────────────────────

    agent = ScreeningAgent(job_role)

    session = AgentSession(
        vad=ctx.proc.userdata["vad"],
        stt=deepgram.STT(model="nova-2"),
        llm=groq.LLM(model="llama-3.3-70b-versatile"),
        tts=cartesia.TTS(
            model="sonic-2",
            voice="794f9389-aac1-45b6-b726-9d9369183238",
        ),
    )

    logger.info("Starting session")

    try:
        await session.start(room=ctx.room, agent=agent)
        logger.info("Session started")
    except Exception:
        logger.exception("Session start failed")
        return

    # ─────────────────────────────────────────
    # Wait For Disconnect
    # ─────────────────────────────────────────

    await disconnect_event.wait()

    # Allow any in-flight STT/LLM responses to complete
    await asyncio.sleep(3)

    logger.info("Call finished")

    await save_transcript(
        call_id=call_id,
        session=session,
        participant_identity=participant.identity,
    )

# ─────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────

if __name__ == "__main__":

    logger.info("Starting worker")

    cli.run_app(
        WorkerOptions(
            entrypoint_fnc=entrypoint,
            prewarm_fnc=prewarm,
        )
    )
    