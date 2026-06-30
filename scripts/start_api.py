"""
start_api.py
============
Convenience launcher for the RBI Analytics FastAPI server.

Usage:
    python scripts/start_api.py
    python scripts/start_api.py --port 8080 --host 0.0.0.0
    python scripts/start_api.py --reload     # development hot-reload
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import uvicorn


def main():
    p = argparse.ArgumentParser(description="Start the RBI Analytics API server.")
    p.add_argument("--host",   default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    p.add_argument("--port",   default=8000, type=int, help="Bind port (default: 8000)")
    p.add_argument("--reload", action="store_true",   help="Enable hot-reload (dev only)")
    p.add_argument("--workers", default=1, type=int,  help="Number of worker processes")
    args = p.parse_args()

    uvicorn.run(
        "api.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        workers=args.workers if not args.reload else 1,
        log_level="info",
    )


if __name__ == "__main__":
    main()
