# Project map

| File | What it does |
|---|---|
| `index.html` | **Front end.** Everything people see: the design, search form, dress cards and shop links. |
| `server.py` | **Back end.** Serves the page, looks up prices and picks the best ones. |
| `CLAUDE.md` | Notes and rules for Claude Code. |
| `MAP.md` | This map. |

## What happens in a search

1. Someone fills in the form in `index.html`.
2. The page asks the server at `/api/search`.
3. `server.py` asks SerpApi, which searches Google Shopping.
4. The server removes poor matches, sorts by price and picks the winners.
5. The page shows the cheapest, the best deal and the rest.

If the price search fails, the page still shows links to the shops.

## Where to change things

| To change | Look in |
|---|---|
| Colors | `index.html`, `:root` near the top |
| Name and intro text | `index.html`, `<title>` and `<header>` |
| Shop links | `index.html`, the `shops` list |
| Countries | `index.html`, the `country` menu, and `server.py`, `COUNTRIES` |
| What counts as a match | `server.py`, `is_match` |
| Color matching | `server.py`, `COLORS` |
| How the best deal is chosen | `server.py`, `deal_score` |
| Search limits | `server.py`, `VISITOR_LIMIT` and `DAILY_LIMIT` |
