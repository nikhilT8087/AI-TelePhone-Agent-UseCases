from livekit import api
from config import settings

async def create_room(room_name: str, call_id: str) -> str:
    lk = api.LiveKitAPI(
        url=settings.LIVEKIT_URL,
        api_key=settings.LIVEKIT_API_KEY,
        api_secret=settings.LIVEKIT_API_SECRET,
    )

    try:
        await lk.room.create_room(
            api.CreateRoomRequest(
                name=room_name,
                metadata=call_id,
                max_participants=2,
                empty_timeout=300,
            )
        )
    finally:
        await lk.aclose()   # always close, even on error

    return room_name

async def create_sip_participant_token(room_name: str, phone: str) -> str:
    """Generate token that Twilio uses to join the room via SIP."""
    token = api.AccessToken(
        api_key=settings.LIVEKIT_API_KEY,
        api_secret=settings.LIVEKIT_API_SECRET,
    ).with_grants(
        api.VideoGrants(room_join=True, room=room_name)
    ).with_identity(f"sip-{phone}")
    return token.to_jwt()
