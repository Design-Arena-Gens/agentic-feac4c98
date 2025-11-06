import os
import json
import time
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

import requests

ALPHAVANTAGE_URL = "https://www.alphavantage.co/query"
MAX_PAIRS_PER_REQUEST = 5  # keep within free-tier rate comfort


def parse_pairs_param(pairs_param: str):
    pairs = []
    if not pairs_param:
        return pairs
    for raw in pairs_param.split(","):
        token = raw.strip().upper().replace("/", "").replace("-", "")
        if len(token) != 6 or not token.isalpha():
            raise ValueError(f"Invalid currency pair: {raw}")
        pairs.append((token[:3], token[3:]))
    return pairs


def fetch_rate(from_symbol: str, to_symbol: str, api_key: str, timeout: int = 20):
    params = {
        "function": "CURRENCY_EXCHANGE_RATE",
        "from_currency": from_symbol,
        "to_currency": to_symbol,
        "apikey": api_key,
    }
    r = requests.get(ALPHAVANTAGE_URL, params=params, timeout=timeout)
    r.raise_for_status()
    data = r.json()
    if "Realtime Currency Exchange Rate" not in data:
        message = data.get("Note") or data.get("Information") or data.get("Error Message") or str(data)
        raise RuntimeError(message)
    item = data["Realtime Currency Exchange Rate"]
    return {
        "from": item.get("1. From_Currency Code"),
        "to": item.get("3. To_Currency Code"),
        "exchange_rate": float(item.get("5. Exchange Rate")),
        "last_refreshed": item.get("6. Last Refreshed"),
        "time_zone": item.get("7. Time Zone"),
        "bid_price": float(item.get("8. Bid Price")) if item.get("8. Bid Price") else None,
        "ask_price": float(item.get("9. Ask Price")) if item.get("9. Ask Price") else None,
    }


class handler(BaseHTTPRequestHandler):
    def _set_headers(self, status_code=200):
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        # Allow same-origin requests (default). Add basic CORS for convenience.
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "s-maxage=30, stale-while-revalidate=30")
        self.end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()

    def do_GET(self):
        start_time = time.time()
        try:
            parsed = urlparse(self.path)
            qs = parse_qs(parsed.query)
            pairs_param = (qs.get("pairs", [""])[0] or "").strip()
            apikey = (qs.get("apikey", [""])[0] or "").strip() or os.environ.get("ALPHAVANTAGE_API_KEY")

            if not pairs_param:
                self._set_headers(400)
                self.wfile.write(json.dumps({"error": "Missing 'pairs' query parameter"}).encode("utf-8"))
                return
            if not apikey:
                self._set_headers(400)
                self.wfile.write(json.dumps({"error": "API key missing. Provide ?apikey=... or set ALPHAVANTAGE_API_KEY"}).encode("utf-8"))
                return

            try:
                pairs = parse_pairs_param(pairs_param)
            except ValueError as ve:
                self._set_headers(400)
                self.wfile.write(json.dumps({"error": str(ve)}).encode("utf-8"))
                return

            limited = False
            if len(pairs) > MAX_PAIRS_PER_REQUEST:
                pairs = pairs[:MAX_PAIRS_PER_REQUEST]
                limited = True

            results = []
            errors = []
            for from_symbol, to_symbol in pairs:
                try:
                    results.append(fetch_rate(from_symbol, to_symbol, apikey))
                except Exception as e:
                    errors.append({"pair": f"{from_symbol}{to_symbol}", "error": str(e)})

            self._set_headers(200)
            self.wfile.write(
                json.dumps(
                    {
                        "results": results,
                        "errors": errors,
                        "limited": limited,
                        "elapsed_ms": int((time.time() - start_time) * 1000),
                    }
                ).encode("utf-8")
            )
        except Exception as e:
            self._set_headers(500)
            self.wfile.write(json.dumps({"error": f"Unexpected server error: {str(e)}"}).encode("utf-8"))
