import asyncio
import json

from livekit import api
from config import (
    LIVEKIT_URL,
    LIVEKIT_API_KEY,
    LIVEKIT_API_SECRET,
    AGENT_NAME
)

async def create_outbound_call(
    candidate_phone: str,
    room_name: str,
):
    lk_api = api.LiveKitAPI(
        url=LIVEKIT_URL,
        api_key=LIVEKIT_API_KEY,
        api_secret=LIVEKIT_API_SECRET,
    )
    metadata = json.dumps({"phone_number": candidate_phone})

    dispatch = await lk_api.agent_dispatch.create_dispatch(
        api.CreateAgentDispatchRequest(
            agent_name=AGENT_NAME, room=room_name, metadata=metadata
        )
    )
    print("created dispatch", dispatch)

    await lk_api.agent_dispatch.list_dispatch(room_name=room_name)

    print(f"📞 Calling {candidate_phone} into room {room_name}")

    await lk_api.aclose()

if __name__ == "__main__":
    asyncio.run(
        create_outbound_call(
            candidate_phone="+919860370894",
            room_name="candidate-screening-003",
        )
    )

