from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

# Allow `python main.py` from project root
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="MyAnydesk — Windows Host + Client (phone or PC → this PC, or connect to another PC)"
    )
    parser.add_argument("--headless", action="store_true", help="Run host without GUI")
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    from host.config import HostConfig
    from host.server import HostServer, local_ips

    cfg = HostConfig.load_or_create()
    if args.port:
        cfg.port = args.port
        cfg.save()

    if args.headless:
        print("MyAnydesk Host (headless)")
        print(f"Desk ID : {cfg.desk_id}")
        print(f"Password: {cfg.password}")
        print(f"Port    : {cfg.port}")
        print("LAN IPs : " + ", ".join(local_ips()))
        server = HostServer(cfg, on_status=print, on_client=print)
        try:
            asyncio.run(server.start())
        except KeyboardInterrupt:
            server.request_stop()
        return

    from host.ui import run_ui

    run_ui()


if __name__ == "__main__":
    main()
