# Dress Deal Finder

A pink, girly website where someone describes a dress and gets real prices, with
the **cheapest** and the **best deal** picked out.

- Live site: https://dress-deal-finder.onrender.com
- See [MAP.md](MAP.md) for what each file does.

## Working with the owner

The owner is new to coding. Explain things in plain language, give one step at a
time, and do the technical steps for them where possible.

## Rules

- Never put the SerpApi key in the code, in GitHub or in chat. This repo is public.
  The key lives only in Render, as the `SERPAPI_KEY` environment variable.
- Keep the look pink and girly: bow, scalloped edge, curly headings, rounded boxes.
- Never show made-up dresses or prices on the live site.
- Use only Python's standard library and plain HTML, CSS and JavaScript, so there
  is nothing to install.
- The SerpApi free plan allows 250 searches a month. Test with sample data where
  possible.

## Running it locally

```bash
python3 server.py
```

Then open http://localhost:8000. Without `SERPAPI_KEY` set, the page still works
but shows only the shop links.

## Publishing a change

1. Commit and push to the `main` branch.
2. In Render, open `dress-deal-finder` and choose **Manual Deploy > Deploy latest
   commit**. It does not deploy by itself.
3. Check the live site. On the free plan it sleeps when unused, so the first visit
   can take about a minute.

An older Render site called `testest` uses this same repo. It has no price search.
