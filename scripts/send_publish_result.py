#!/usr/bin/env python3
"""Send a signed, idempotent publication result to the configured TriCoach endpoint."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import sys
import time
import urllib.error
import urllib.request


def canonical_json(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def resolve_callback_url(raw_url: str) -> str:
    cleaned = raw_url.strip().rstrip("/")
    if cleaned.endswith("/internal/plan-publish-result"):
        return cleaned
    return f"{cleaned}/internal/plan-publish-result"


def build_payload(args: argparse.Namespace) -> dict:
    payload: dict = {
        "status": args.status, "commit_sha": args.commit_sha or None,
        "manifest_sha256": args.manifest_sha256 or None,
        "error_code": (args.error_code or None),
    }
    if args.proposal_id is not None:
        payload["proposal_id"] = args.proposal_id
    if args.version is not None:
        payload["version_number"] = args.version
    if args.version_id is not None:
        payload["version_id"] = args.version_id
    return payload


def validate_args(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    # A failed event is unauthenticated, so its version fields must not be
    # trusted. The normal published/duplicate path still requires all three.
    if args.status == "failed":
        return
    missing = [name for name, value in (
        ("--proposal-id", args.proposal_id), ("--version", args.version),
        ("--version-id", args.version_id),
    ) if value is None]
    if missing:
        parser.error(f"the following arguments are required: {', '.join(missing)}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--status", choices=["published", "failed"], required=True)
    parser.add_argument("--proposal-id", type=int)
    parser.add_argument("--version", type=int)
    parser.add_argument("--version-id", type=int)
    parser.add_argument("--commit-sha", default="")
    parser.add_argument("--manifest-sha256", default="")
    parser.add_argument("--error-code", default="")
    args = parser.parse_args()
    validate_args(parser, args)
    raw_url = os.environ.get("TRICOACH_CALLBACK_URL", "").strip()
    secret = os.environ.get("LINK_SIGNING_SECRET", "")
    if not raw_url or not secret:
        print("TriCoach callback configuration is missing", file=sys.stderr)
        return 2
    callback_url = resolve_callback_url(raw_url)
    payload = build_payload(args)
    body = canonical_json(payload)
    signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    request = urllib.request.Request(
        callback_url, data=body, method="POST",
        headers={"Content-Type": "application/json", "X-TriCoach-Signature": signature},
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                result = json.loads(response.read(64_000))
                if response.status != 200 or result.get("ok") is not True:
                    raise RuntimeError("callback_not_confirmed")
            if args.version is None:
                print(f"PASS: TriCoach recorded {args.status}")
            else:
                print(f"PASS: TriCoach recorded {args.status} for version {args.version}")
            return 0
        except (OSError, urllib.error.URLError, ValueError, RuntimeError) as exc:
            if attempt == 2:
                print(f"TriCoach callback failed: {type(exc).__name__}", file=sys.stderr)
                return 1
            time.sleep(5)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
