# browsy

Reads a web form as a short numbered list and fills it in one step, in a browser an agent already has open. Built as a companion for NVIDIA NOCA. The earlier Rust engine is on the `v1` branch.

## Layout

- `src/browsy/page.js` runs inside the page. `read()` finds fields and their labels, `fill()` sets values with ordinary page events.
- `src/browsy/forms.py` turns that into text, keeps field numbers stable, and repeats a fill until it holds.
- `src/browsy/browser.py` is the small part of the Chrome DevTools protocol we need.
- `src/browsy/server.py` is the MCP server: `read_form` and `fill_form`.
- `bench/` has 20 made-up old-style forms with known answers, the scoring, and the comparison with NOCA's browser tools.

## Commands

```bash
uv run pytest                          # needs a Chrome-based browser; set BROWSY_TEST_BROWSER if it isn't found
python bench/run.py --check            # can every benchmark form be solved?
python bench/run.py --help
python bench/report.py results.jsonl
```

## Rules

- Never submit a form. That belongs to the agent, under its own approval rules.
- Accuracy first, then time, then tokens. A value in the wrong field is worse than a blank.
- Report what the page shows after a fill, not what was asked for. Refuse a choice that could mean two options.
- Label rules must be general. Never write one for a single form or site.
- Only look at failures from the `study` forms. `select` and `final` exist to show whether a change holds up on forms nobody tuned for, so read their totals only.
- Every layout fix gets a small example in `tests/pages/`.
