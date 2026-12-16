"""The real app (``main:app``) with one route only the real-server tests use
(tests/test_startup.py): it answers after a pause without holding the event
loop, so a request can be in flight when SIGTERM arrives. Every other route,
middleware and start-up step is the real app's."""

import asyncio

from main import app


@app.get("/probe/pause")
async def pause(seconds: float) -> dict:
    print(f"probe: pausing {seconds} s", flush=True)  # the test waits for this line
    await asyncio.sleep(seconds)
    return {"paused": seconds}
