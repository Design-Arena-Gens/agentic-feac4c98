#!/usr/bin/env python3
import argparse
import os
import sys
import time
import json
from typing import Dict, List, Tuple

import requests

ALPHAVANTAGE_URL = "https://www.alphavantage.co/query"


def parse_pairs(pairs_arg: str) -> List[Tuple[str, str]]:
    pairs: List[Tuple[str, str]] = []
    if not pairs_arg:
        return pairs
    for raw in pairs_arg.split(","):
        token = raw.strip().upper().replace("/", "").replace("-", "")
        if len(token) != 6 or not token.isalpha():
            raise ValueError(f"Invalid currency pair: {raw}. Use formats like EURUSD or EUR/USD")
        pairs.append((token[:3], token[3:]))
    return pairs


def fetch_rate(from_symbol: str, to_symbol: str, api_key: str, timeout: int = 20) -> Dict:
    params = {
        "function": "CURRENCY_EXCHANGE_RATE",
        "from_currency": from_symbol,
        "to_currency": to_symbol,
        "apikey": api_key,
    }
    response = requests.get(ALPHAVANTAGE_URL, params=params, timeout=timeout)
    response.raise_for_status()
    data = response.json()
    if "Realtime Currency Exchange Rate" not in data:
        # Alpha Vantage often returns note on rate limiting or error
        message = data.get("Note") or data.get("Information") or data.get("Error Message") or str(data)
        raise RuntimeError(f"Alpha Vantage error for {from_symbol}{to_symbol}: {message}")

    item = data["Realtime Currency Exchange Rate"]
    # Normalize keys
    rate_info = {
        "from": item.get("1. From_Currency Code"),
        "to": item.get("3. To_Currency Code"),
        "exchange_rate": float(item.get("5. Exchange Rate")),
        "last_refreshed": item.get("6. Last Refreshed"),
        "time_zone": item.get("7. Time Zone"),
        "bid_price": float(item.get("8. Bid Price")) if item.get("8. Bid Price") else None,
        "ask_price": float(item.get("9. Ask Price")) if item.get("9. Ask Price") else None,
    }
    return rate_info


def main():
    parser = argparse.ArgumentParser(description="Simple Forex Scanner using Alpha Vantage")
    parser.add_argument(
        "--pairs",
        required=True,
        help="Comma-separated currency pairs (e.g., EURUSD,GBPUSD or EUR/USD,GBP/USD)",
    )
    parser.add_argument(
        "--apikey",
        default=os.environ.get("ALPHAVANTAGE_API_KEY"),
        help="Alpha Vantage API key (or set ALPHAVANTAGE_API_KEY)",
    )
    parser.add_argument(
        "--sleep",
        type=float,
        default=0.0,
        help="Seconds to sleep between API calls (helps avoid rate limits)",
    )
    parser.add_argument(
        "--format",
        choices=["table", "json"],
        default="table",
        help="Output format",
    )

    args = parser.parse_args()

    if not args.apikey:
        print("Error: Provide --apikey or set ALPHAVANTAGE_API_KEY", file=sys.stderr)
        sys.exit(2)

    try:
        pairs = parse_pairs(args.pairs)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(2)

    results: List[Dict] = []
    errors: List[str] = []

    for idx, (from_symbol, to_symbol) in enumerate(pairs):
        try:
            info = fetch_rate(from_symbol, to_symbol, args.apikey)
            results.append(info)
        except Exception as e:
            errors.append(f"{from_symbol}{to_symbol}: {e}")
        if args.sleep and idx < len(pairs) - 1:
            time.sleep(args.sleep)

    if args.format == "json":
        payload = {"results": results, "errors": errors}
        print(json.dumps(payload, indent=2))
        return

    # Pretty table output
    if results:
        # Determine column widths
        headers = ["PAIR", "RATE", "BID", "ASK", "LAST_REFRESHED", "TZ"]
        rows = []
        for r in results:
            pair = f"{r.get('from')}/{r.get('to')}"
            rows.append([
                pair,
                f"{r.get('exchange_rate')}",
                "" if r.get("bid_price") is None else f"{r.get('bid_price')}",
                "" if r.get("ask_price") is None else f"{r.get('ask_price')}",
                r.get("last_refreshed") or "",
                r.get("time_zone") or "",
            ])
        widths = [
            max(len(headers[i]), max((len(row[i]) for row in rows), default=0))
            for i in range(len(headers))
        ]
        line = " | ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
        sep = "-+-".join("-" * w for w in widths)
        print(line)
        print(sep)
        for row in rows:
            print(" | ".join(row[i].ljust(widths[i]) for i in range(len(headers))))

    if errors:
        print("\nWarnings/Errors:")
        for msg in errors:
            print(f"- {msg}")


if __name__ == "__main__":
    main()
