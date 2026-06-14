# FitFindr 🛍️

FitFindr is an AI agent that helps you find a secondhand clothing item, style it against your existing wardrobe, and generate a shareable outfit caption. You describe what you're looking for in plain language; the agent searches a resale dataset, picks the best match, suggests outfits using pieces you already own, and writes a casual "fit card" caption for it. A Gradio web UI ties it all together.

---

## 1. Project Overview

The agent runs a fixed-but-conditional three-step workflow over three tools:

```
User query ──► parse_query ──► search_listings ──► suggest_outfit ──► create_fit_card ──► fit card
                                     │ (no matches)
                                     └──► stop early with a helpful error
```

- **Data** — `data/listings.json` (40 mock secondhand listings) and `data/wardrobe_schema.json` (wardrobe format + a 10-item example wardrobe + an empty template), loaded via `utils/data_loader.py`.
- **Tools** — `tools.py`: `search_listings`, `suggest_outfit`, `create_fit_card`. The two styling tools call the Groq API (model `llama-3.3-70b-versatile`).
- **Planning loop + state** — `agent.py`: `parse_query`, `_new_session`, and `run_agent` (the orchestrator).
- **UI** — `app.py`: a Gradio interface whose `handle_query` calls `run_agent` and maps the result onto three output panels.
- **Tests** — `tests/` (25 tests across `test_tools.py`, `test_agent.py`, `test_app.py`), all runnable offline.

---

## 2. Setup

```bash
# 1. Install dependencies (groq, python-dotenv, gradio, pytest)
pip install -r requirements.txt

# 2. Add your Groq API key (free key at https://console.groq.com)
echo "GROQ_API_KEY=your_key_here" > .env

# 3. Sanity-check the data loads
python utils/data_loader.py
```

> **Note on the interpreter:** if you installed into a virtualenv at `.venv/`, prefix commands with `.venv/bin/python` (e.g. `.venv/bin/python app.py`). The examples below use a bare `python` for readability.

The Groq key is only needed for the two LLM-backed tools (`suggest_outfit`, `create_fit_card`) and the live demo. `search_listings` and the entire test suite run **without** a key.

---

## 3. Tool Inventory

All three tools live in `tools.py` and can be called and tested independently.

### `search_listings(description, size=None, max_price=None) -> list[dict]`

| Parameter | Type | Meaning |
|-----------|------|---------|
| `description` | `str` | Free-text keywords describing the item, e.g. `"vintage graphic tee"`. |
| `size` | `str \| None` | Optional size filter (e.g. `"M"`, `"8"`). Format-tolerant; `None` skips it. |
| `max_price` | `float \| None` | Optional inclusive price ceiling; `None` skips it. |

**Output:** a `list[dict]` of matching listings sorted by relevance (best first). Each listing dict has `id`, `title`, `description`, `category`, `style_tags`, `size`, `condition`, `price`, `colors`, `brand`, `platform`. Returns `[]` when nothing matches.

**Purpose / how it works:** loads listings with `load_listings()`, applies the price and size filters, scores each remaining listing by counting distinct query keywords found across its `title`, `description`, `category`, `style_tags`, `colors`, and `brand` (helpers `_keywords` + `_listing_tokens`), drops zero-score listings, and sorts by score descending. Size matching (`_size_matches`) is case-insensitive and tolerant of the dataset's varied formats (`"M"`, `"S/M"`, `"W30 L30"`, `"US 8"`).

### `suggest_outfit(new_item, wardrobe) -> str`

| Parameter | Type | Meaning |
|-----------|------|---------|
| `new_item` | `dict` | A listing dict (the item being considered), typically `search_listings`' top result. |
| `wardrobe` | `dict` | A wardrobe dict shaped `{"items": [...]}`. May be empty. |

**Output:** a non-empty `str` with 1–2 outfit suggestions.

**Purpose:** if `wardrobe["items"]` is non-empty, it builds a prompt listing the user's pieces and asks Groq (`llama-3.3-70b-versatile`, temperature 0.7) to pair the new item with specific named pieces. If the wardrobe is empty, it instead asks for general styling advice for the item.

### `create_fit_card(outfit, new_item) -> str`

| Parameter | Type | Meaning |
|-----------|------|---------|
| `outfit` | `str` | The outfit suggestion string from `suggest_outfit`. |
| `new_item` | `dict` | The listing dict, used to mention name, price, and platform. |

**Output:** a 2–4 sentence `str` caption (Instagram/TikTok OOTD style).

**Purpose:** guards against an empty `outfit`, then asks Groq (temperature 0.95, so captions vary) for a casual caption mentioning the item name, price, and platform once each.

> All three Groq calls go through a single helper, `_call_llm(prompt, temperature=0.7)`, which uses `_get_groq_client()` (reads `GROQ_API_KEY` from `.env`).

---

## 4. Planning Loop

`run_agent(query: str, wardrobe: dict) -> dict` in `agent.py` orchestrates the tools deterministically — the sequence is fixed, but it **branches on tool results** rather than blindly calling everything.

```
1. session = _new_session(query, wardrobe)
2. session["parsed"] = parse_query(query)          # regex, not an LLM
3. session["search_results"] = search_listings(description, size, max_price)

   IF search_results is empty:
       session["error"] = "No listings matched <criteria>. Try loosening …"
       RETURN session                              # ← early exit (steps 4–6 skipped)

4. session["selected_item"] = search_results[0]    # top-ranked match
5. session["outfit_suggestion"] = suggest_outfit(selected_item, wardrobe)

   IF outfit_suggestion is empty/whitespace:
       session["error"] = "Found a listing but couldn't generate an outfit …"
       RETURN session                              # ← early exit (step 6 skipped)

6. session["fit_card"] = create_fit_card(outfit_suggestion, selected_item)
7. RETURN session                                  # error is None on success
```

**Conditional logic:**
- **No search results →** the only path that aborts the whole run. `suggest_outfit` and `create_fit_card` are never called.
- **Empty wardrobe →** *not* a loop branch; `suggest_outfit` absorbs it internally (general advice), so the pipeline continues normally.
- **Empty outfit →** a second early-exit guard so `create_fit_card` is never called with nothing to caption.

`parse_query` extracts `max_price` (e.g. `"under $30"`, `"less than 40 dollars"`, `"$25"`), `size` (e.g. `"size M"`, `"size 8"`, word forms like `"medium" → "M"`), and the leftover `description`, returning `{"description", "size", "max_price"}`.

---

## 5. State Management

A single `session` dict, created by `_new_session(query, wardrobe)`, is the single source of truth for one interaction. Each step writes its output into the dict; the next step reads its input from it. Nothing persists across interactions — every call to `run_agent` starts a fresh session.

| Key | Type | Set when | Read by |
|-----|------|----------|---------|
| `query` | `str` | At init | `parse_query` |
| `parsed` | `dict` | After parsing | `search_listings` args |
| `search_results` | `list[dict]` | After search | empty-check, item selection |
| `selected_item` | `dict \| None` | After a non-empty search | `suggest_outfit`, `create_fit_card`, UI |
| `wardrobe` | `dict` | At init (from UI choice) | `suggest_outfit` |
| `outfit_suggestion` | `str \| None` | After `suggest_outfit` | `create_fit_card`, UI |
| `fit_card` | `str \| None` | After `create_fit_card` | UI |
| `error` | `str \| None` | On any early exit | caller / UI (checked first) |

The caller checks `session["error"]` first: if it is not `None`, the run ended early and the output fields are `None`.

---

## 6. Error Handling Strategy

Each tool degrades gracefully — it returns a useful value instead of raising — and the planning loop handles the one fatal case (no matches).

| Tool | Failure mode | Strategy | Concrete example |
|------|--------------|----------|------------------|
| `search_listings` | Nothing matches the query/filters | Return `[]`, never raise. The loop turns this into a user-facing error. | `search_listings("designer ballgown", size="XXS", max_price=5.0)` → `[]` |
| `suggest_outfit` | Wardrobe is empty | Take the general-advice branch instead of naming owned pieces | `suggest_outfit(item, get_empty_wardrobe())` → general styling advice string |
| `suggest_outfit` / `create_fit_card` | Groq call raises (network/key/etc.) | `try/except` around `_call_llm` returns a non-empty fallback string | LLM down → `"Couldn't generate an outfit suggestion right now (…). As a starting point, …"` |
| `create_fit_card` | `outfit` is empty/whitespace | Return a descriptive error string, no LLM call | `create_fit_card("", item)` → `"Can't create a fit card — no outfit suggestion was provided. Generate an outfit with suggest_outfit() first."` |
| `run_agent` | `search_results` empty | Set `session["error"]`, return early — skip both styling tools | error = `"No listings matched 'designer ballgown' · size XXS · under $5. Try loosening the size or price, …"` |
| `handle_query` (UI) | Empty query, or `session["error"]` set | Empty query → prompt; agent error → show it in panel 1, blank panels 2 & 3 | `handle_query("   ", …)` → `("Please enter what you are looking for.", "", "")` |

---

## 7. Testing

The full suite (25 tests) runs **offline** — the Groq calls and `run_agent` are monkeypatched in tests, so no API key or network is needed.

```bash
python -m pytest tests/ -v          # all 25 tests
python -m pytest tests/test_tools.py -v   # 11 tool tests only
```

Reproduce just the failure-handling tests:

```bash
python -m pytest tests/ -k "empty or no_results or no_match or error_goes" -v
```

Run the agent and app directly:

```bash
python agent.py     # CLI: prints a happy-path run and a no-results run
python app.py       # launches the Gradio UI (default http://localhost:7860)
```

See `tests/TEST_SUMMARY.md` for a full per-test breakdown and live-API smoke-test results.

---

## 8. Happy-Path Example

**Query:** `vintage graphic tee under $30, size M`

```bash
python -c "
from agent import run_agent
from utils.data_loader import get_example_wardrobe
s = run_agent('vintage graphic tee under \$30', get_example_wardrobe())
print(s['selected_item']['title'], '— \$', s['selected_item']['price'])
print(s['outfit_suggestion'][:120])
print(s['fit_card'][:120])
"
```

What happens: `parse_query` extracts `max_price=30.0`; `search_listings` returns matches and `selected_item` becomes the top one (e.g. *Y2K Baby Tee — Butterfly Print, $18*); `suggest_outfit` pairs it with wardrobe pieces (baggy jeans, chunky sneakers); `create_fit_card` writes a caption mentioning the tee, `$18`, and `depop`. In the UI, the three panels show the formatted listing, the outfit idea, and the fit card. `session["error"]` is `None`.

---

## 9. Failure-Path Example

**Query:** `designer ballgown size XXS under $5` (nothing in the dataset matches)

```bash
python -c "
from agent import run_agent
from utils.data_loader import get_example_wardrobe
s = run_agent('designer ballgown size XXS under \$5', get_example_wardrobe())
assert s['error'] is not None
assert s['outfit_suggestion'] is None and s['fit_card'] is None
print(s['error'])
"
```

Output:

```
No listings matched 'designer ballgown' · size XXS · under $5. Try loosening the size or price, or describing the item with different keywords.
```

`search_listings` returns `[]`, so `run_agent` sets `session["error"]` and returns **before** calling `suggest_outfit` or `create_fit_card`. In the UI, `handle_query` shows this message in the first panel and leaves the other two blank. (The test `test_run_agent_no_results_returns_early` enforces that both styling tools are never called on this path.)

---

## 10. Spec Reflection

**One way the spec (planning.md) helped:** writing the per-tool specs up front — exact signatures, return types, and *failure behavior* — meant the implementation was unambiguous. The "return `[]`, never raise" contract for `search_listings` and the "empty wardrobe → general advice" rule for `suggest_outfit` were decided in planning, so the code and the tests had a precise target instead of being reverse-engineered after the fact.

**One way the implementation diverged:** the spec didn't anticipate how inconsistent the real `size` values in `listings.json` are (`"M"`, `"S/M"`, `"W30 L30"`, `"US 8"`, `"One Size"`). The plan implied a simple case-insensitive size filter, but the implementation grew a dedicated `_size_matches` helper (token split on `/` and whitespace, plus a substring fallback) and word-form normalization in `parse_query` (`"medium" → "M"`). A small stopword list was also added to keep filler words from inflating relevance scores. These weren't in the original spec — they emerged from looking at the actual data.

---

## 11. AI Usage

I used **Claude Code** throughout, giving it specific sections of `planning.md` as the spec and verifying every output against tests rather than trusting it blindly.

**Example 1 — `search_listings`.** I gave Claude Code the Tool 1 spec (exact signature, the keyword-scoring approach, the size/price filtering rules, and the "empty list not exception" contract) and pointed it at `load_listings()` and a sample of `listings.json`. It produced the filter-then-score-then-sort implementation plus the `_keywords` / `_listing_tokens` helpers. **What I changed/verified:** I tested it against real queries and found the dataset's size formats were messier than the spec assumed, so I had it add the `_size_matches` helper and a stopword list; I confirmed correctness with `test_search_respects_max_price`, `test_search_results_sorted_by_relevance`, and the no-match tests.

**Example 2 — the planning loop.** I gave Claude Code the Planning Loop, State Management, and Error Handling sections plus the architecture diagram, and asked it to implement `run_agent` with the two early-return guards and full session bookkeeping. It produced the pipeline in `agent.py`. **What I changed/verified:** I wrote/ran `test_run_agent_no_results_returns_early`, which wires `suggest_outfit` and `create_fit_card` to raise if called, proving the no-results path exits before reaching them; I also verified the happy path end-to-end against the live Groq API (top listing, outfit, and caption all produced).
