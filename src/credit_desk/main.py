from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from .config import settings
from .db import State
from .desk import Desk
from .front_door import FrontDoor
from .redact import RedactingFormatter, remember_secret
from .relay import Relay


def main() -> None:
    ap = argparse.ArgumentParser(prog="credit-desk")
    ap.add_argument("command", choices=["listen", "act"], help="listen reads everything and changes nothing, act runs the policy")
    args = ap.parse_args()
    handler = logging.StreamHandler()
    handler.setFormatter(RedactingFormatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler])
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    s = settings()
    if not s.relay_key:
        sys.exit("SIMHOURS_RELAY_KEY is empty. Add the operator endpoint's relay key to .env first.")
    remember_secret(s.relay_key)
    asyncio.run(serve(s, args.command))


async def serve(s, mode: str) -> None:
    state = State(s.data)
    policy = None
    if mode == "act":
        from .policy import Policy
        policy = Policy()
    desk = Desk(state, s.recordings, mode=mode, policy=policy)
    door = FrontDoor(state, desk, s.name)
    await door.recover()
    await Relay(s.relay_url, s.relay_key, door.handlers()).run_forever()
