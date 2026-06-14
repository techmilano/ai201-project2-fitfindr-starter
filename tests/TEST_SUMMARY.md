# FitFindr — Milestone 3 Test Summary

**Date:** 2026-06-14
**Scope:** `tools.py` — the three required tools (`search_listings`, `suggest_outfit`, `create_fit_card`)
**Environment:** Python 3.12.3, pytest 9.1.0, groq 0.15.0, model `llama-3.3-70b-versatile`

---

## 1. Automated tests (`tests/test_tools.py`)

Run offline — the Groq call (`tools._call_llm`) is monkeypatched, so no API key or network is required.

```
$ .venv/bin/python -m pytest tests/test_tools.py -v
```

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

## 2. Live API smoke test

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
| Automated unit tests (offline, mocked LLM) | ✅ 10/10 passed |
| Required test cases (search results, empty results, max_price, empty wardrobe, empty outfit) | ✅ all covered |
| Live Groq API integration (all three tools) | ✅ verified end-to-end |
| Function signatures preserved per planning.md | ✅ unchanged |

Milestone 3 is complete and verified — both offline and against the live API.
