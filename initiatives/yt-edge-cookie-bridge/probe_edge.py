#!/usr/bin/env python3
"""Verify the bridge without printing or persisting cookie values."""

from __future__ import annotations

import argparse

from edge_cookie_bridge import BridgeError, request_cookies


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="HTTPS YouTube video URL")
    args = parser.parse_args()
    try:
        cookies = request_cookies(args.url)
    except (BridgeError, ValueError) as error:
        parser.error(str(error))
    names = sorted(
        str(cookie.get("name")) for cookie in cookies if cookie.get("name")
    )
    print(f"Bridge OK: {len(cookies)} cookies available.")
    print("Cookie names: " + ", ".join(names))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

