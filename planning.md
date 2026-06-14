# FitFindr — planning.md

> Complete this document before writing any implementation code.
> Your spec and agent diagram are what you'll use to direct AI tools (Claude, Copilot, etc.) to generate your implementation — the more specific they are, the more useful the generated code will be.
> Your planning.md will be reviewed as part of your submission.
> Update it before starting any stretch features.

## Description

FitFindr helps a user find a secondhand clothing item, compare it against their current wardrobe, and generate a shareable outfit caption. The agent first parses the user's request into search parameters, calls `search_listings`, and stops early with a helpful message if no listings are found. If a listing is found, the selected item is saved in session state, passed to `suggest_outfit` with the wardrobe, and then the outfit suggestion is passed to `create_fit_card`. The whole interaction is a conditional three-step workflow orchestrated by a planning loop, with a single session dict carrying state between steps. The agent normally flows from search to outfit suggestion to fit card, but it branches based on tool results — especially stopping early when search returns no matches.

## Tools

List every tool your agent will use. For each tool, fill in all four fields.
You must have at least 3 tools. The three required tools are listed — add any additional tools below them.

### Tool 1: search_listings

**Signature:**
```python
search_listings(description: str, size: str | None = None, max_price: float | None = None) -> list[dict]
```

**What it does:**
Searches the mock listings dataset (`data/listings.json`, loaded via `load_listings()`) for items matching the description, scoring each listing by keyword overlap and applying optional size and price filters. Returns the matching listings sorted best-match-first.

**Input parameters:**
- `description` (str): Free-text keywords describing what the user wants, e.g. `"vintage graphic tee"`. Used for relevance scoring against each listing's `title`, `description`, `style_tags`, `colors`, and `category`.
- `size` (str | None): Size string to filter by, or `None` to skip size filtering. Matching is case-insensitive and tolerant of format variation (listing sizes look like `"M"`, `"W30 L30"`, `"S/M"`, `"8"`), so a substring/normalized comparison is used rather than exact equality.
- `max_price` (float | None): Inclusive price ceiling, or `None` to skip price filtering.

**What it returns:**
A `list[dict]` of matching listings, sorted by relevance score (highest first). Each listing dict contains: `id`, `title`, `description`, `category`, `style_tags` (list), `size`, `condition`, `price` (float), `colors` (list), `brand` (str or None), `platform` (`depop` / `thredUp` / `poshmark`). Listings that score 0 on keyword overlap are dropped.

**What happens if it fails or returns nothing:**
Returns an empty list `[]` — it never raises. An empty result is a valid, expected outcome (e.g. the deliberate no-results test query). The planning loop is responsible for detecting the empty list and stopping early with a user-facing message; the tool itself does not produce that message.

---

### Tool 2: suggest_outfit

**Signature:**
```python
suggest_outfit(new_item: dict, wardrobe: dict) -> str
```

**What it does:**
Given a candidate thrifted item and the user's wardrobe, asks the LLM (Groq) to suggest 1–2 complete outfits that pair the new item with specific, named pieces the user already owns.

**Input parameters:**
- `new_item` (dict): A listing dict (the item the user is considering), typically the top result from `search_listings`. Provides name, category, colors, and style tags for the prompt.
- `wardrobe` (dict): A wardrobe dict shaped as `{"items": [...]}` per `data/wardrobe_schema.json`. Each item has `id`, `name`, `category`, `colors`, `style_tags`, and optional `notes`. May be empty (`{"items": []}`).

**What it returns:**
A non-empty `str` containing the outfit suggestion(s). When the wardrobe has items, the suggestions reference specific pieces by name and explain why they work together.

**What happens if it fails or returns nothing:**
If `wardrobe["items"]` is empty, the tool does not error — it falls back to general styling advice for the item (what kinds of pieces pair well, what vibe/occasion it suits). It always returns a non-empty string rather than raising or returning `""`.

---

### Tool 3: create_fit_card

**Signature:**
```python
create_fit_card(outfit: str, new_item: dict) -> str
```

**What it does:**
Generates a short, shareable, casual outfit caption (an OOTD-style post) for the thrifted find, based on the outfit suggestion and the item details. Uses a higher LLM temperature so captions vary across runs.

**Input parameters:**
- `outfit` (str): The outfit suggestion string returned by `suggest_outfit`.
- `new_item` (dict): The listing dict for the thrifted item, used to mention the item name, price, and platform naturally (once each).

**What it returns:**
A 2–4 sentence `str` usable as an Instagram/TikTok caption — casual and authentic, capturing the outfit vibe in specific terms.

**What happens if it fails or returns nothing:**
If `outfit` is empty or whitespace-only, it returns a descriptive error-message string rather than raising an exception, so the caller can surface it without crashing.

---

### Additional Tools (if any)

None for Milestone 2. The three required tools cover the full interaction. Any stretch tools (e.g. a `parse_query` LLM helper or a `compare_prices` tool) will be added here and this document updated before implementation.

---

## Planning Loop

**How does your agent decide which tool to call next?**

The planning loop (`run_agent(query, wardrobe)` in `agent.py`) runs a deterministic, fixed pipeline rather than letting the LLM pick tools. It branches only on tool results — specifically the empty-search early return. The logic:

```
1. session = _new_session(query, wardrobe)

2. Parse query → description, size, max_price.
   Store in session["parsed"].

3. results = search_listings(description, size, max_price)
   Store in session["search_results"].
   IF results is empty:
       session["error"] = "No listings matched '<query>'. Try loosening the
                           size or price, or different keywords."
       RETURN session            # ← early return, skip steps 4–6

4. session["selected_item"] = results[0]   # top-ranked listing

5. session["outfit_suggestion"] = suggest_outfit(selected_item, wardrobe)

6. session["fit_card"] = create_fit_card(outfit_suggestion, selected_item)

7. RETURN session                 # error is None on success
```

**Conditions that change behavior:**
- Empty search results → set `session["error"]` and return early (never call `suggest_outfit` with no item).
- Empty wardrobe → handled *inside* `suggest_outfit` (general advice), so the loop itself does not branch on it.
- Missing/empty outfit → handled *inside* `create_fit_card` (returns an error string), so the loop does not branch on it.

**How it knows it's done:**
The loop completes after step 6 returns a fit card, or terminates early at step 3. The caller checks `session["error"]` first: if non-`None`, the run ended early and `outfit_suggestion` / `fit_card` are `None`.

---

## State Management

**How does information from one tool get passed to the next?**

A single `session` dict (built by `_new_session()`) is the single source of truth for one user interaction. Each step writes its output into the dict; the next step reads its input from the dict. Tools themselves are stateless pure-ish functions — all continuity lives in `session`.

Fields tracked:

| Field | Set by | Consumed by |
|-------|--------|-------------|
| `query` | `_new_session` (raw user input) | parse step |
| `parsed` | parse step (`{description, size, max_price}`) | `search_listings` |
| `search_results` | `search_listings` | early-return check, item selection |
| `selected_item` | item selection (`results[0]`) | `suggest_outfit`, `create_fit_card`, UI |
| `wardrobe` | `_new_session` (from UI choice) | `suggest_outfit` |
| `outfit_suggestion` | `suggest_outfit` | `create_fit_card`, UI |
| `fit_card` | `create_fit_card` | UI |
| `error` | any step that ends early | caller / UI (checked first) |

The Gradio handler (`handle_query` in `app.py`) selects the wardrobe from the radio choice, calls `run_agent`, then reads `error`, `selected_item`, `outfit_suggestion`, and `fit_card` off the returned session to populate the three output panels. State does not persist across interactions — each query gets a fresh session.

---

## Error Handling

For each tool, describe the specific failure mode you're handling and what the agent does in response.

| Tool | Failure mode | Agent response |
|------|-------------|----------------|
| search_listings | No results match the query (empty list returned) | Planning loop sets `session["error"]` with a helpful "no matches, try loosening filters" message and returns early — `suggest_outfit`/`create_fit_card` are never called. |
| suggest_outfit | Wardrobe is empty (`items == []`) | Tool detects the empty wardrobe and returns general styling advice for the item instead of specific pairings — never raises, always returns a non-empty string. |
| create_fit_card | Outfit input is missing or incomplete (empty/whitespace string) | Tool guards the input and returns a descriptive error-message string rather than raising, so the UI can display it gracefully. |

Additional guards: `app.py`'s `handle_query` returns early with an error message if the user submits an empty query, before `run_agent` is called. The Groq client raises a clear `ValueError` if `GROQ_API_KEY` is missing from `.env`.

---

## Architecture

```mermaid
flowchart TD
    U["User query + wardrobe choice<br/>(Gradio app.py)"] --> H["handle_query()"]
    H -->|empty query| EQ["Return error to panel 1"]
    H -->|valid| RA["run_agent(query, wardrobe)<br/>Planning Loop — agent.py"]

    RA --> P["Parse query →<br/>description / size / max_price"]
    P --> T1["search_listings()"]

    subgraph TOOLS [Tools — tools.py]
        T1
        T2["suggest_outfit()"]
        T3["create_fit_card()"]
    end

    T1 -->|empty list| ERR["session.error = 'no matches'<br/>early return"]
    T1 -->|results| SEL["selected_item = results[0]"]
    SEL --> T2
    T2 --> T3
    T3 --> DONE["session complete<br/>(error = None)"]

    subgraph STATE [Session State — session dict]
        S[("query, parsed,<br/>search_results,<br/>selected_item, wardrobe,<br/>outfit_suggestion,<br/>fit_card, error")]
    end

    P <-.-> S
    T1 <-.-> S
    T2 <-.-> S
    T3 <-.-> S
    ERR -.-> S

    ERR --> OUT["handle_query maps session → 3 panels"]
    DONE --> OUT
    OUT --> R["🛍️ Top listing | 👗 Outfit idea | ✨ Fit card"]
```

**Reading the diagram:** the planning loop drives a fixed sequence `search_listings → suggest_outfit → create_fit_card`. Every tool reads and writes the shared session state (dotted lines). The only conditional branch is the early-return error path when `search_listings` returns an empty list; the other two tools handle their own degraded inputs internally and never break the chain. The Gradio handler maps the final session — success or error — onto the three output panels.

---

## AI Tool Plan

For each part of the implementation below, I describe which AI tool I'll use, what I'll give it as input, what I expect it to produce, and how I'll verify the output matches this spec before moving on.

**Tool used throughout:** Claude Code (CLI, in this repo). It can read the existing scaffold, the data files, and this planning.md directly, so my prompts reference the relevant section by name rather than pasting it.

**Milestone 3 — Individual tool implementations:**
- **`search_listings`** — I'll give Claude Code the Tool 1 spec (exact signature, scoring approach, size/price filtering rules, empty-list-not-exception contract) and point it at `load_listings()` and a sample of `data/listings.json`. I expect a pure function that filters then keyword-scores then sorts. **Verify:** run it against (a) `"vintage graphic tee"` (expect tee-like tops first), (b) a query with `max_price=20` (assert all results ≤ 20), (c) the `"designer ballgown size XXS under $5"` no-results query (assert `[]`, no exception), and a size-format case like `"M"` vs `"W30 L30"`.
- **`suggest_outfit`** — I'll give Claude Code the Tool 2 spec plus the wardrobe schema, emphasizing the empty-wardrobe fallback and the Groq client helper already in `tools.py`. I expect a function that branches on `wardrobe["items"]` and builds an appropriate prompt. **Verify:** call once with `get_example_wardrobe()` (check it names real wardrobe pieces) and once with `get_empty_wardrobe()` (check it still returns useful non-empty general advice).
- **`create_fit_card`** — I'll give Claude Code the Tool 3 spec, stressing the casual caption style, the once-each mention of name/price/platform, the higher temperature, and the empty-`outfit` guard. **Verify:** call with a real outfit string (check 2–4 sentences, mentions price + platform, reads like an OOTD post) and with `""` (assert a descriptive error string, no exception); run twice to confirm captions vary.

**Milestone 4 — Planning loop and state management:**
- **`run_agent` (agent.py)** — I'll give Claude Code the Planning Loop, State Management, and Error Handling sections plus the Mermaid diagram, and ask it to implement the loop exactly as specified, including the early return on empty search and storing every intermediate in the session dict. **Verify:** run the `__main__` block — the happy-path query should populate `selected_item`, `outfit_suggestion`, and `fit_card` with `error is None`; the no-results query should set `error` and leave the output fields `None`.
- **`handle_query` (app.py)** — I'll give Claude Code the app.py docstring TODO and the State Management table, asking it to guard empty queries, pick the wardrobe from the radio choice, call `run_agent`, and map the session onto the three panels (error → panel 1, blanks elsewhere). **Verify:** launch `python app.py`, run an example query end-to-end, and run the deliberate no-results query to confirm the error shows in panel 1 with the other panels empty.

**General verification discipline:** I implement and test each tool in isolation before wiring it into `run_agent`, and I review every generated function against the exact signature and failure-mode contract in this document before trusting it — "looks plausible" is not acceptance; matching the spec and passing the listed checks is.

---

## A Complete Interaction (Step by Step)

Write out what a full user interaction looks like from start to finish — tool call by tool call. Use a specific example query.

**Example user query:** "I'm looking for a vintage graphic tee under $30. I mostly wear baggy jeans and chunky sneakers. What's out there and how would I style it?"

**Step 1 — Parse + search.** `run_agent` creates a fresh session and parses the query into `{description: "vintage graphic tee", size: None, max_price: 30.0}`, stored in `session["parsed"]`. It calls `search_listings("vintage graphic tee", None, 30.0)`. The tool filters out anything over $30, scores the rest by keyword overlap with title/description/style_tags, drops zero-score listings, and returns the ranked matches into `session["search_results"]`.

**Step 2 — Select + suggest.** Results are non-empty, so the loop does **not** early-return. It sets `session["selected_item"] = results[0]` (the top-ranked tee). It calls `suggest_outfit(selected_item, wardrobe)` with the example wardrobe; the LLM pairs the tee with named pieces (e.g. the baggy straight-leg jeans and chunky white sneakers) and the result is stored in `session["outfit_suggestion"]`.

**Step 3 — Caption.** The loop calls `create_fit_card(outfit_suggestion, selected_item)`. The LLM returns a casual 2–4 sentence caption that mentions the tee's name, price, and platform once each and captures the vibe; it's stored in `session["fit_card"]`. The loop returns the session with `error = None`.

**Final output to user:** The Gradio UI displays three panels — **🛍️ Top listing found** (formatted `selected_item`: title, price, size, condition, platform), **👗 Outfit idea** (the outfit suggestion), and **✨ Your fit card** (the shareable caption). If instead the search had returned nothing (e.g. "designer ballgown size XXS under $5"), the user would see only a helpful "no matches — try loosening size/price or keywords" message in the first panel and the other two blank.
