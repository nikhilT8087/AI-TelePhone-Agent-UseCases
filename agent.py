import asyncio
import json

from dotenv import load_dotenv

from livekit import agents, rtc, api
from livekit.agents import JobContext, WorkerOptions, cli, AgentSession, Agent, AgentServer, get_job_context, \
    function_tool, RunContext
from livekit.agents.voice import room_io
from livekit.plugins import noise_cancellation, silero
from livekit.plugins.turn_detector.multilingual import MultilingualModel

from config import SIP_TRUNK_ID, AGENT_NAME

load_dotenv(".env.local")


# -----------------------------
# Assistant Definition
# -----------------------------

class Assistant(Agent):


    def __init__(self, dial_info) -> None:
        SYSTEM_PROMPT = (
            "You are a helpful voice AI assistant. "
            "You greet the caller and offer assistance. "
            "You speak clearly, naturally, and concisely."
        )
        super().__init__(
            instructions=SYSTEM_PROMPT,
        )
        # keep reference to the participant for transfers
        self.participant: rtc.RemoteParticipant | None = None

        self.dial_info = dial_info

    async def on_enter(self) -> None:
        await self.session.say(
            text="Hi, I am Rahul. I am your assistant. How can I help you?",
            allow_interruptions=False,
        )

    def set_participant(self, participant: rtc.RemoteParticipant):
        self.participant = participant

    async def hangup(self):
        """Helper function to hang up the call by deleting the room"""

        job_ctx = get_job_context()
        await job_ctx.api.room.delete_room(
            api.DeleteRoomRequest(
                room=job_ctx.room.name,
            )
        )

    @function_tool()
    async def end_call(self, ctx: RunContext):
        """Called when the user wants to end the call"""
        print(f"ending the call for {self.participant.identity}")

        # let the agent finish speaking
        current_speech = ctx.session.current_speech
        if current_speech:
            await current_speech.wait_for_playout()

        await self.hangup()

    @function_tool()
    async def detected_answering_machine(self, ctx: RunContext):
        """Called when the call reaches voicemail. Use this tool AFTER you hear the voicemail greeting"""
        print(f"detected answering machine for {self.participant.identity}")
        await self.hangup()


# -----------------------------
# Agent Entrypoint (IMPORTANT)
# -----------------------------
server = AgentServer()

@server.rtc_session(agent_name=AGENT_NAME)
async def my_agent(ctx: agents.JobContext):
    print(f"connecting to room {ctx.room.name}")
    await ctx.connect()

    # when dispatching the agent, we'll pass it the approriate info to dial the user
    # dial_info is a dict with the following keys:
    # - phone_number: the phone number to dial
    # - transfer_to: the phone number to transfer the call to when requested
    dial_info = json.loads(ctx.job.metadata)
    participant_identity = phone_number = dial_info["phone_number"]

    session = AgentSession(
        stt="assemblyai/universal-streaming:en",
        llm="openai/gpt-4.1-mini",
        tts="elevenlabs/eleven_turbo_v2_5:iP95p4xoKVk53GoZ742B",
        vad=silero.VAD.load(),
        turn_detection=MultilingualModel(),
    )

    agent = Assistant(dial_info)

    # start the session first before dialing, to ensure that when the user picks up
    # the agent does not miss anything the user says
    session_started = asyncio.create_task(
        session.start(
            room=ctx.room,
            agent=agent,
            room_options=room_io.RoomOptions(
                audio_input=room_io.AudioInputOptions(
                    noise_cancellation=lambda params: noise_cancellation.BVCTelephony() if params.participant.kind == rtc.ParticipantKind.PARTICIPANT_KIND_SIP else noise_cancellation.BVC(),
                ),
            ),
        )
    )

    # `create_sip_participant` starts dialing the user
    try:
        await ctx.api.sip.create_sip_participant(
            api.CreateSIPParticipantRequest(
                room_name=ctx.room.name,
                sip_trunk_id=SIP_TRUNK_ID,
                sip_call_to=phone_number,
                participant_identity=participant_identity,
                # function blocks until user answers the call, or if the call fails
                wait_until_answered=True,
            )
        )

        # wait for the agent session start and participant join
        await session_started
        participant = await ctx.wait_for_participant(identity=participant_identity)
        print(f"participant joined: {participant.identity}")

        agent.set_participant(participant)

    except api.TwirpError as e:
        print(
            f"error creating SIP participant: {e.message}, "
            f"SIP status: {e.metadata.get('sip_status_code')} "
            f"{e.metadata.get('sip_status')}"
        )
        ctx.shutdown()

    # await session.generate_reply(
    #     instructions="Hello, this is an automated call. How can I help you today?"
    # )


if __name__ == "__main__":
    agents.cli.run_app(server)







# async def entrypoint(ctx: JobContext):
#     print("🤖 AGENT JOB RECEIVED:", ctx.room.name)
#
#     agent = VoicePipelineAgent(
#         stt="assemblyai/universal-streaming:en",
#         llm="openai/gpt-4.1-mini",
#         tts="cartesia/sonic-3:9626c31c-bec5-4cca-baa8-f8ba9e84c8bc",
#         vad=silero.VAD.load(),
#         turn_detection=MultilingualModel(),
#     )
#
#     await agent.start(
#         room=ctx.room,
#         agent=Assistant(),
#         room_options=room_io.RoomOptions(
#             audio_input=room_io.AudioInputOptions(
#                 noise_cancellation=lambda
#                     params: noise_cancellation.BVCTelephony() if params.participant.kind == rtc.ParticipantKind.PARTICIPANT_KIND_SIP else noise_cancellation.BVC(),
#             ),
#         ),
#     )
#
#     # 🔑 WAIT FOR SIP PARTICIPANT
#     sip_participant = await ctx.wait_for_participant(
#         kind=[rtc.ParticipantKind.PARTICIPANT_KIND_SIP]
#     )
#
#     print("📞 SIP participant connected:", sip_participant.identity)
#
#     # small carrier-safe delay
#     await asyncio.sleep(0.5)
#
#     # 🔊 SPEAK
#     await agent.say("Hello, this is an automated call. How can I help you today?")
#
#
# # -----------------------------
# # Run Worker
# # -----------------------------
#
# if __name__ == "__main__":
#     cli.run_app(
#         WorkerOptions(
#             entrypoint_fnc=entrypoint,
#             agent_name="TelephoneAgent",  # 🔑 MUST MATCH SIP CALL
#         )
#     )