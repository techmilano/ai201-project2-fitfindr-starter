# FitFindr — Milestone 3 & 4 Test Summary

**Date:** 2026-06-14
**Scope:** `tools.py` (Milestone 3 — the three required tools `search_listings`, `suggest_outfit`, `create_fit_card`) and `agent.py` (Milestone 4 — the `parse_query` helper and `run_agent` planning loop)
**Environment:** Python 3.12.3, pytest 9.1.0, groq 0.15.0, model `llama-3.3-70b-versatile`

Run the whole suite offline (LLM/tool calls are monkeypatched, so no API key or network is required):

```
$ .venv/bin/python -m pytest tests/ -v
```

**Result: 19 passed in ~0.22s** (10 tool tests + 9 agent tests).

---

## 1. Milestone 3 — tool tests (`tests/test_tools.py`)

Run offline — the Groq call (`tools._call_llm`) is monkeypatched.

| # | Test | Covers | Result |
|---|------|--------|--------|
| 1 | `test_search_returns_results` | Search returns matching listings | ✅ PASS |
| 2 | `test_search_empty_results_returns_empty_list` | No matches → `[]`, no exception | ✅ PASS |
| 3 | `test_search_respects_max_price` | No result exceeds the price ceiling | ✅ PASS |
| 4 | `test_search_results_sorted_by_relevance` | Results ordered by keyword-overlap score | ✅ PASS |
| 5 | `test_suggest_outfit_handles_empty_wardrobe` | Empty wardrobe → general advice path | ✅ PASS |
| 6 | `test_suggest_outfit_uses_wardrobe_pieces` | Populated wardrobe items reach the prompt | ✅ PASS |
| 7 | `test_suggest_outfit_degrades_on_llm_error` | LLM failure → non-empty fallback string | ✅ PASS |
| 8 | `test_create_fit_card_handles_empty_outfit` | Empty outfit → descriptive error, no LLM call | ✅ PASS |
| 9 | `test_create_fit_card_returns_caption` | Valid outfit → caption text returned | ✅ PASS |
| 10 | `test_create_fit_card_degrades_on_llm_error` | LLM failure → non-empty fallback caption | ✅ PASS |

**Result: 10 passed in 0.24s.**

The five required cases are covered by tests 1, 2, 3, 5, and 8; the rest are added coverage for relevance ordering, the wardrobe-aware path, and graceful LLM-error degradation.

---

## 2. Milestone 4 — planning-loop tests (`tests/test_agent.py`)

Run offline — the three tools (`search_listings`, `suggest_outfit`, `create_fit_card`) are monkeypatched at the agent module level, so each test drives a specific branch of `run_agent` deterministically. `parse_query` is a pure regex helper tested directly.

| # | Test | Covers | Result |
|---|------|--------|--------|
| 1 | `test_parse_query_price_and_size` | Extracts `$30` + `size M` | ✅ PASS |
| 2 | `test_parse_query_numeric_shoe_size` | Numeric shoe size (`size 8`) | ✅ PASS |
| 3 | `test_parse_query_word_size_and_dollars` | Word size (`medium`→`M`) + strips "dollars" | ✅ PASS |
| 4 | `test_parse_query_no_filters` | No price/size → clean description pass-through | ✅ PASS |
| 5 | `test_run_agent_happy_path` | All session fields populated; call order search→outfit→card | ✅ PASS |
| 6 | `test_run_agent_selects_top_result` | `selected_item is results[0]` | ✅ PASS |
| 7 | `test_run_agent_no_results_returns_early` | Empty search → `error` set; tools **not** called | ✅ PASS |
| 8 | `test_run_agent_empty_outfit_returns_early` | Empty outfit → `error` set; `create_fit_card` **not** called | ✅ PASS |
| 9 | `test_run_agent_empty_wardrobe_still_completes` | Empty wardrobe completes (handled in `suggest_outfit`) | ✅ PASS |

**Result: 9 passed.**

Tests 7 and 8 are the key Milestone 4 correctness guards — the mocked tools raise `AssertionError` if called, proving the loop does **not** call `suggest_outfit` when search returns `[]`, and does **not** call `create_fit_card` when the outfit suggestion is empty.

---

## 3. Live API smoke test

Run against the real Groq API (`GROQ_API_KEY` from `.env`) to confirm end-to-end behavior beyond the mocked unit tests.

### `search_listings("vintage graphic tee", max_price=40)`
- Returned **26 results**.
- Top match: **Y2K Baby Tee — Butterfly Print — $18.00**.
- ✅ Price filter and relevance ranking working.

### `suggest_outfit(top_item, example_wardrobe)`
Named specific wardrobe pieces with reasoning:
> 1. Pair the Y2K Baby Tee with the **Baggy straight-leg jeans** and **Chunky white sneakers** … casual, playful vibe.
> 2. Alternatively, pair the Y2K Baby Tee with the **Wide-leg khaki trousers** and **Black combat boots** … earthy tones ground the print, boots add edge.

✅ Wardrobe-aware path references real owned items.

### `suggest_outfit(top_item, empty_wardrobe)`
> The Y2K Baby Tee with a butterfly print is a delightful and playful piece. To style it, consider pairing it with … a flowy skirt in a neutral shade … high-waisted jeans or a flowy maxi skirt … cottagecore-inspired look.

✅ Empty-wardrobe path returns general styling advice (no specific owned items referenced).

### `create_fit_card(outfit, top_item)`
> "Just scored the cutest Y2K Baby Tee with a butterfly print on **Depop** for **$18** and I'm obsessed. Paired it with my fave baggy straight-leg jeans and chunky white sneakers for a laid-back, weekend vibe that's giving me major skater chick meets 90s kid. …"

✅ Casual OOTD caption mentions item name, **$18**, and **Depop** once each.

---

## Summary

| Check | Status |
|-------|--------|
| Automated tests (offline, mocked LLM/tools) | ✅ 19/19 passed (10 tools + 9 agent) |
| Milestone 3 required cases (search results, empty results, max_price, empty wardrobe, empty outfit) | ✅ all covered |
| Milestone 4 branches (parse_query, happy path, no-results early return, empty-outfit early return) | ✅ all covered |
| "Don't call suggest_outfit on `[]`" / "don't call create_fit_card on empty outfit" guards | ✅ asserted in tests 7 & 8 |
| Live Groq API integration (all three tools + full `run_agent` pipeline) | ✅ verified end-to-end |
| Function signatures preserved per planning.md | ✅ unchanged |

Milestones 3 and 4 are complete and verified — both offline (19/19 tests) and against the live API.
