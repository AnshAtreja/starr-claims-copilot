"""Run the mock core: python -m core_mock [--busy-rate 0.2] [--latency 20 30] (`make core-mock`).

A busy rate makes calls fail with SYSTEM_BUSY; a latency above the client's timeout makes it lose
answers to work the core has done. Stop the process to see a core that is down.
"""

import argparse
from pathlib import Path

import uvicorn

from core_mock.app import create_app
from core_mock.policies import load_policies
from core_mock.system import CoreSystem


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8090)
    parser.add_argument("--policies", type=Path, help="JSON file of policies to add")
    parser.add_argument("--latency", type=float, nargs=2, default=(2.0, 6.0), metavar="SECONDS")
    parser.add_argument("--busy-rate", type=float, default=0.0, help="share of calls, 0 to 1")
    args = parser.parse_args()
    policies = load_policies(args.policies)
    low, high = args.latency
    print(f"mock core on port {args.port}: {len(policies)} policies, replies in {low} to {high} s")
    app = create_app(CoreSystem(policies), latency=(low, high), busy_rate=args.busy_rate)
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
