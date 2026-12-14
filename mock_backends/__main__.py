"""Run the mock backends as standalone HTTP services.

    python -m mock_backends            # clinic on :8001, flourish on :8002
"""
import argparse
import asyncio

import uvicorn

from . import create_clinic_app, create_flourish_app


async def _serve(host: str, clinic_port: int, flourish_port: int) -> None:
    servers = [
        uvicorn.Server(uvicorn.Config(create_clinic_app(), host=host, port=clinic_port, log_level="info")),
        uvicorn.Server(uvicorn.Config(create_flourish_app(), host=host, port=flourish_port, log_level="info")),
    ]
    await asyncio.gather(*(s.serve() for s in servers))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run MOCK clinic and Flourish backends.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--clinic-port", type=int, default=8001)
    parser.add_argument("--flourish-port", type=int, default=8002)
    args = parser.parse_args()
    asyncio.run(_serve(args.host, args.clinic_port, args.flourish_port))


if __name__ == "__main__":
    main()
