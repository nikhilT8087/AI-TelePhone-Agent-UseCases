## VoiceHRAgent

VoiceHRAgent is a LiveKit-powered outbound calling agent tailored for HR use cases. It can dial candidates through SIP trunks, greet them with a custom voice persona, and either assist directly or transfer the call. The agent combines AssemblyAI speech-to-text, OpenAI GPT-4.1-mini reasoning, and ElevenLabs speech synthesis with LiveKit room orchestration.

Future branches can host additional role-specific agents while sharing the same core infrastructure in this repository.

### Features

- **Automated dialing workflow** – `main.py` provisions a LiveKit Agent Dispatch that dials a specified phone number and assigns the worker defined in `agent.py`.
- **Voice-first conversations** – The agent opens with a configurable greeting and converses naturally using GPT-4.1-mini.
- **Telephony-ready audio pipeline** – Combines Silero VAD, multilingual turn detection, and LiveKit noise-cancellation presets optimized for SIP calls.
- **Hangup & voicemail tools** – Function tools (`end_call`, `detected_answering_machine`) let the agent gracefully terminate calls or respond to voicemail detection.

### Project Layout

| File | Purpose |
| --- | --- |
| `agent.py` | Defines the `Assistant` agent, LiveKit session pipeline, and SIP dialing flow via `AgentServer`. |
| `main.py` | Convenience script for creating outbound call dispatches tied to the configured agent. |
| `config.py` | Loads environment variables required by both the dispatcher and agent. |
| `pyproject.toml` / `uv.lock` | Python project + dependency definitions (LiveKit agents, plugins, dotenv). |
| `.env.local` | Local-only secrets (not committed). |

### Prerequisites

- Python **3.13+** (matches `pyproject.toml` requirement).
- [LiveKit Cloud](https://livekit.io/) project with:
  - API key/secret.
  - SIP trunk set up (LiveKit SIP or connected carrier) and inbound number if needed.
- AssemblyAI, OpenAI, and ElevenLabs credentials linked within your LiveKit project (or configured per provider guides).
- `uv` (recommended) or `pip` for dependency installation.

### Setup

1. **Install dependencies**
   ```bash
   uv sync
   ```
   _or_
   ```bash
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt  # generate via `uv pip compile` if needed
   ```

2. **Environment configuration** – create `.env.local` (copied from `.env.example` when added) and set:

   | Variable | Description |
   | --- | --- |
   | `LIVEKIT_URL` | Your LiveKit server URL (e.g., `wss://example-host.livekit.cloud`). |
   | `LIVEKIT_API_KEY` / `LIVEKIT_API_SECRET` | API credentials with agent + SIP permissions. |
   | `LIVEKIT_SIP_TRUNK_ID` | Trunk identifier returned by LiveKit. |
   | `FROM_PHONE` | (Optional) LiveKit phone number for caller ID. |

   `config.py` also sets `AGENT_NAME = "TelephoneAgent"`; ensure the same name is registered with LiveKit Agent Dispatch.

### Running the Agent Worker

Start the agent server so LiveKit can dispatch jobs to it:

```bash
uv run python agent.py
# or
python agent.py
```

What happens:
1. `AgentServer` registers `my_agent` as an RTC session handler bound to `AGENT_NAME`.
2. Incoming dispatch jobs (from `main.py` or LiveKit console) trigger `ctx.connect()` and build an `AgentSession` with STT/LLM/TTS components.
3. The worker places an outbound SIP call using `LIVEKIT_SIP_TRUNK_ID`. When the callee joins, `Assistant` handles the dialog and can invoke tools to hang up.

### Customizing the Experience

- Update the system prompt and greeting inside `Assistant.__init__` and `on_enter` in `agent.py`.
- Swap providers by editing the `AgentSession` arguments (e.g., different TTS voice or LLM).
- Extend behavior by adding more `@function_tool` methods for routing, CRM logging, etc.

### Creating an Outbound Call Dispatch

`main.py` demonstrates how to trigger an outbound call programmatically via LiveKit’s Agent Dispatch API:

```python
asyncio.run(
    create_outbound_call(
        candidate_phone="+19998887777",
        room_name="candidate-screening-001",
    )
)
```

1. `create_outbound_call` builds an API client using the env-configured credentials.
2. It submits a `CreateAgentDispatchRequest` referencing `AGENT_NAME` and attaches the target phone number as metadata.
3. The metadata is deserialized inside `agent.py` to know which number to dial once the worker starts.

> **Tip:** You can schedule calls by running this script for each candidate or invoking it from another service.

### Troubleshooting

- **SIP call fails immediately** – confirm `LIVEKIT_SIP_TRUNK_ID` exists, and the caller ID matches a verified number.
- **Agent never speaks / no audio** – ensure AssemblyAI and ElevenLabs are enabled for your LiveKit project and that you started the worker before dispatching.
- **Dispatch created but no worker** – check that `AGENT_NAME` in LiveKit Dashboard exactly matches `config.py`.
- **Voicemail loops** – expand `detected_answering_machine` with extra logic (e.g., leave message) or adjust VAD sensitivity.

### Next Steps

- Add an `.env.example` template to simplify onboarding.
- Write integration tests that simulate dispatch metadata parsing.
- Productize by connecting CRM/webhooks to log call outcomes.

