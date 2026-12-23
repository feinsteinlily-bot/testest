"""Dress Deal Finder server.

Serves index.html and looks up live prices through SerpApi's Google Shopping
search. The private key is read from the SERPAPI_KEY environment variable, so
it never appears in the code or in the browser.
"""
import json
import os
import re
import threading
import time
from collections import OrderedDict, defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import urlopen

PAGE = Path(__file__).with_name("index.html")
COUNTRIES = {"us", "uk", "gr", "ie", "de", "fr", "it", "es", "nl", "ca", "au", "il"}
CACHE_SECONDS = 60 * 60
VISITOR_LIMIT = 10  # new searches per visitor per 10 minutes
DAILY_LIMIT = int(os.environ.get("DAILY_SEARCH_LIMIT", "50"))

# Things that match a dress search but are not a dress someone can wear.
NOT_A_DRESS = {"doll", "dolls", "barbie", "pattern", "patterns", "dog", "cat", "shoes",
               "kids", "girls", "toddler", "baby", "infant", "sticker", "hanger"}
FILLER = {"a", "an", "the", "with", "and", "in", "of", "for", "size", "dress", "dresses", "gown", "gowns"}
COLORS = {word: group[0] for group in (
    ("pink", "blush", "fuchsia", "magenta", "rose"), ("red", "scarlet", "crimson"),
    ("burgundy", "maroon", "wine"), ("green", "olive", "sage", "emerald"),
    ("blue", "navy", "cobalt", "teal", "turquoise"), ("purple", "lilac", "lavender", "violet", "plum"),
    ("yellow", "mustard"), ("orange", "coral", "rust"), ("brown", "chocolate"), ("black",),
    ("white", "ivory", "cream"), ("beige", "champagne", "nude", "tan"),
    ("grey", "gray", "charcoal"), ("gold",), ("silver",),
) for word in group}
USED = re.compile(r"\b(pre-?owned|pre-?loved|second[- ]?hand|used|refurbished)\b", re.I)

lock = threading.Lock()
cache = OrderedDict()
visitors = defaultdict(deque)
today = {"date": "", "count": 0}


class SearchError(Exception):
    def __init__(self, status, code):
        super().__init__(code)
        self.status, self.code = status, code


def fetch(params):
    """Ask SerpApi for Google Shopping results."""
    try:
        with urlopen("https://serpapi.com/search.json?" + urlencode(params), timeout=30) as reply:
            return json.load(reply)
    except HTTPError as error:
        # Log only the status: the address contains the private key.
        print(f"SerpApi returned {error.code}", flush=True)
        raise SearchError(502, "quota" if error.code == 429 else "search_failed")
    except (OSError, ValueError) as error:
        print(f"SerpApi request failed: {type(error).__name__}", flush=True)
        raise SearchError(502, "search_failed")


def words(text):
    return set(re.findall(r"[^\W_]+", text.lower()))


def web_link(value):
    return value if isinstance(value, str) and value.startswith("https://") else None


def number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def tidy(item):
    """Keep only what the page needs, or None if the item is unusable."""
    price = number(item.get("extracted_price"))
    url = web_link(item.get("product_link")) or web_link(item.get("link"))
    title = item.get("title")
    if not price or price <= 0 or not url or not title:
        return None
    old = number(item.get("extracted_old_price"))
    details = " ".join([title, str(item.get("second_hand_condition") or ""),
                        *map(str, item.get("extensions") or [])])
    return {
        "title": title,
        "shop": item.get("source") or "Unknown shop",
        "price": price,
        "priceText": item.get("price") or str(price),
        "oldPriceText": item.get("old_price") if old and old > price else None,
        "discount": round((1 - price / old) * 100) if old and old > price else 0,
        "rating": number(item.get("rating")),
        "reviews": number(item.get("reviews")) or 0,
        "delivery": item.get("delivery"),
        "image": web_link(item.get("thumbnail")),
        "used": bool(USED.search(details)),
        "url": url,
    }


def colors(text):
    return {COLORS[word] for word in words(text) if word in COLORS}


def is_match(title, wanted):
    """A wearable dress whose title has at least half of the words asked for."""
    have, asked = words(title), words(wanted)
    if (have & NOT_A_DRESS) - asked:
        return False
    if not have & {"dress", "dresses", "gown", "gowns"}:
        return False
    if colors(wanted) and colors(title) and not colors(wanted) & colors(title):
        return False
    key = asked - FILLER
    return not key or len(key & have) * 2 >= len(key)


def deal_score(item):
    """Discount counts most; a well-reviewed dress gets up to 20 extra points."""
    score = min(item["discount"], 70)
    if item["rating"] and item["reviews"] >= 10:
        score += max(0, item["rating"] - 3) * 10
    return score


def rank(raw, wanted, condition, max_price):
    items = [i for i in map(tidy, raw) if i]
    if max_price:
        items = [i for i in items if i["price"] <= max_price]
    if condition == "new":
        items = [i for i in items if not i["used"]]
    matches = [i for i in items if is_match(i["title"], wanted)]
    exact = bool(matches)
    results = sorted(matches or items, key=lambda i: i["price"])[:24]
    if not exact:
        return {"exact": False, "results": results, "cheapest": None, "best": None, "color": None}
    # Many titles leave out the color, so pick from the ones that confirm it.
    asked = colors(wanted)
    sure = [n for n, i in enumerate(results) if asked & colors(i["title"])]
    choices = sure or range(len(results))
    best = max(choices, key=lambda n: deal_score(results[n]))
    if deal_score(results[best]) <= 0:
        best = None
    return {"exact": True, "results": results, "cheapest": choices[0], "best": best,
            "color": " or ".join(sorted(asked)) if sure else None}


def spend_search(visitor):
    """Count a paid lookup, refusing it if a limit is reached."""
    now, date = time.time(), time.strftime("%Y-%m-%d", time.gmtime())
    with lock:
        if today["date"] != date:
            today.update(date=date, count=0)
            visitors.clear()
        recent = visitors[visitor]
        while recent and recent[0] < now - 600:
            recent.popleft()
        if len(recent) >= VISITOR_LIMIT:
            raise SearchError(429, "slow_down")
        if today["count"] >= DAILY_LIMIT:
            raise SearchError(429, "quota")
        recent.append(now)
        today["count"] += 1


def search(query, visitor):
    def get(name):
        return query.get(name, [""])[0].strip()

    dress, size = get("dress")[:150], get("size")[:20]
    country, condition = get("country"), get("condition")
    if not dress:
        raise SearchError(400, "no_dress")
    if country not in COUNTRIES:
        country = "us"
    budget = get("max")
    max_price = int(budget) if re.fullmatch(r"[0-9]{1,6}", budget) else 0

    key = os.environ.get("SERPAPI_KEY", "").strip()
    if not key:
        raise SearchError(503, "not_set_up")

    text = dress if words(dress) & {"dress", "dresses", "gown", "gowns"} else f"{dress} dress"
    if size:
        text += f" size {size}"
    if condition == "used":
        text = f"second hand {text}"
    params = {"engine": "google_shopping", "q": text, "gl": country, "hl": "en"}
    if max_price:
        params["max_price"] = max_price

    cache_key = json.dumps([params, condition]).lower()
    with lock:
        saved = cache.get(cache_key)
        if saved and saved[0] > time.time() - CACHE_SECONDS:
            return saved[1]

    spend_search(visitor)
    data = fetch({**params, "api_key": key})
    answer = rank(data.get("shopping_results") or [], dress, condition, max_price)
    with lock:
        cache[cache_key] = (time.time(), answer)
        while len(cache) > 300:
            cache.popitem(last=False)
    return answer


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        if url.path in ("/", "/index.html"):
            self.reply(200, "text/html; charset=utf-8", PAGE.read_bytes())
        elif url.path == "/healthz":
            self.reply(200, "text/plain", b"ok")
        elif url.path == "/api/search":
            visitor = self.headers.get("X-Forwarded-For", self.client_address[0]).split(",")[0].strip()
            try:
                status, body = 200, search(parse_qs(url.query), visitor)
            except SearchError as error:
                status, body = error.status, {"error": error.code}
            self.reply(status, "application/json", json.dumps(body).encode())
        else:
            self.reply(404, "text/plain", b"Not found")

    do_HEAD = do_GET

    def reply(self, status, kind, body):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def log_message(self, *args):
        pass  # Don't record what visitors search for.


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    print(f"Dress Deal Finder is running on port {port}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
