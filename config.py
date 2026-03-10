import os
from dotenv import load_dotenv
load_dotenv(".env.local")

LIVEKIT_URL = os.getenv("LIVEKIT_URL")
LIVEKIT_API_KEY = os.getenv("LIVEKIT_API_KEY")
LIVEKIT_API_SECRET = os.getenv("LIVEKIT_API_SECRET")

SIP_TRUNK_ID = os.getenv("LIVEKIT_SIP_TRUNK_ID")

FROM_PHONE = os.getenv("FROM_PHONE")   # your LiveKit number

AGENT_NAME = "TelephoneAgent"
