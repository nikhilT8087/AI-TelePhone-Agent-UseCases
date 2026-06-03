import asyncio
import subprocess
import sys
import os
from pathlib import Path

BASE_DIR = Path(__file__).parent


async def run_process(name: str, cmd: list[str], env: dict = None):
    """Run a subprocess and stream its output with a label prefix."""
    process = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        env={**os.environ, **(env or {})},
        cwd=BASE_DIR,
    )

    async def stream_output():
        while True:
            line = await process.stdout.readline()
            if not line:
                break
            print(f"[{name}] {line.decode().rstrip()}", flush=True)

    await stream_output()
    return process


async def main():
    print("Starting Voice Agent...\n")

    python = sys.executable

    # Start both processes concurrently
    await asyncio.gather(
        run_process(
            name="API",
            cmd=[python, "-m", "uvicorn", "app.main:app", "--port", "8000", "--host", "0.0.0.0"],
        ),
        run_process(
            name="WORKER",
            cmd=[python, "-m", "app.agent.worker", "dev"],
        ),
    )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nShutting down...")
