from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.walmart_readonly import WalmartReadOnlyClient


def fetch_inventory(client: WalmartReadOnlyClient, limit: int, max_pages: int) -> dict:
    inventories: list[dict] = []
    next_cursor: str | None = None
    pages_fetched = 0
    total_count: int | None = None

    for _ in range(max_pages):
        params = {"limit": limit}
        if next_cursor:
            params["nextCursor"] = next_cursor

        payload = client.get("/v3/inventories", params=params)
        pages_fetched += 1
        meta = payload.get("meta") or {}
        total_count = meta.get("totalCount", total_count)
        page_items = (payload.get("elements") or {}).get("inventories") or []
        if isinstance(page_items, dict):
            page_items = [page_items]
        inventories.extend(page_items)

        next_cursor = meta.get("nextCursor")
        if not next_cursor:
            break
    else:
        raise RuntimeError(f"Inventory pagination exceeded max pages ({max_pages})")

    if total_count is not None and len(inventories) < int(total_count):
        raise RuntimeError(
            f"Inventory pagination incomplete: fetched {len(inventories)} of {total_count} items"
        )

    return {
        "meta": {
            "totalCount": total_count if total_count is not None else len(inventories),
            "pagesFetched": pages_fetched,
            "fetchedCount": len(inventories),
            "nextCursor": None,
        },
        "elements": {"inventories": inventories},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch a complete dated Walmart inventory snapshot.")
    parser.add_argument("--env-file", required=True, help="Credential file, or a non-existent path when using environment variables.")
    parser.add_argument("--store-label", required=True, help="Store label, for example WM9 or WM12.")
    parser.add_argument("--output-dir", default="data/inventory_history")
    parser.add_argument("--timezone", default="Asia/Shanghai")
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--max-pages", type=int, default=20)
    args = parser.parse_args()

    now = datetime.now(ZoneInfo(args.timezone))
    payload = fetch_inventory(
        WalmartReadOnlyClient.from_env_file(args.env_file),
        limit=args.limit,
        max_pages=args.max_pages,
    )
    payload["snapshot"] = {
        "storeLabel": args.store_label,
        "capturedAt": now.isoformat(timespec="seconds"),
        "timezone": args.timezone,
    }

    output_dir = Path(args.output_dir) / args.store_label
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{now:%Y-%m-%d}.json"
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {output_path} ({payload['meta']['fetchedCount']} inventory items)")


if __name__ == "__main__":
    main()
