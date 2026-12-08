"""Run the tracker:  python -m tracker  [--port 8000] [--db tracker.db] [--seed]"""

import argparse
import webbrowser

import uvicorn

from .app import create_app
from .db import Database
from .seed import seed


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="tracker", description="Internship Application Tracker")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--db", default="tracker.db", help="SQLite file (created if missing)")
    p.add_argument("--seed", action="store_true", help="add 10 fictional sample applications first")
    p.add_argument("--no-browser", action="store_true", help="don't open the dashboard automatically")
    args = p.parse_args(argv)

    if args.seed:
        print(f"Added {seed(Database(args.db))} sample applications to {args.db}")
    url = f"http://{args.host}:{args.port}"
    print(f"Dashboard: {url}   (Ctrl+C to stop)")
    if not args.no_browser:
        webbrowser.open(url)
    uvicorn.run(create_app(args.db), host=args.host, port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
