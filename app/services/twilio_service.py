from twilio.rest import Client
from twilio.base.exceptions import TwilioRestException
from fastapi import HTTPException

def initiate_outbound_call(to_number: str, room_name: str) -> str:
    from config import settings

    client = Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)

    # Remove spaces from phone number
    from_number = settings.TWILIO_FROM_NUMBER.replace(" ", "")

    twiml_url       = f"{settings.BASE_URL}/calls/twiml?room={room_name}"
    status_callback = f"{settings.BASE_URL}/calls/twilio-webhook"

    try:
        call = client.calls.create(
            to=to_number,
            from_=from_number,
            url=twiml_url,
            status_callback=status_callback,
            status_callback_method="POST",
            status_callback_event=["initiated", "ringing", "answered", "completed"],
        )
        return call.sid

    except TwilioRestException as e:
        if e.code == 21219:
            raise HTTPException(400, f"Number {to_number} unverified on trial account")
        if e.code == 21212:
            raise HTTPException(400, f"FROM number invalid: {from_number}")
        raise HTTPException(500, f"Twilio error {e.code}: {e.msg}")
