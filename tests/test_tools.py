"""
Tests for the three FitFindr tools in tools.py.

The LLM-backed tools (suggest_outfit, create_fit_card) are tested with the
Groq call mocked out, so these run offline and don't need a real API key.
"""

import pytest

import tools
from utils.data_loader import get_empty_wardrobe, get_example_wardrobe


# ── search_listings ───────────────────────────────────────────────────────────

def test_search_returns_results():
    """A broad query against real data returns at least one matching listing."""
    results = tools.search_listings("vintage denim jeans")
    assert isinstance(results, list)
    assert len(results) > 0
    assert all(isinstance(r, dict) and "title" in r for r in results)


def test_search_empty_results_returns_empty_list():
    """A query that matches nothing returns [] rather than raising."""
    results = tools.search_listings(
        "designer ballgown", size="XXS", max_price=5.0
    )
    assert results == []


def test_search_respects_max_price():
    """No returned listing exceeds the given price ceiling."""
    cap = 30.0
    results = tools.search_listings("jeans jacket tee", max_price=cap)
    assert len(results) > 0  # sanity: there is something under the cap
    assert all(r["price"] <= cap for r in results)


def test_search_results_sorted_by_relevance():
    """Results come back in non-increasing relevance order."""
    results = tools.search_listings("vintage denim streetwear")
    keywords = tools._keywords("vintage denim streetwear")
    scores = [len(keywords & tools._listing_tokens(r)) for r in results]
    assert scores == sorted(scores, reverse=True)


def test_search_keyword_no_match_returns_empty():
    """
    Failure mode (Milestone 5): keyword scoring drops every listing — with no
    size/price filters applied — still returns [] and does not raise.
    """
    results = tools.search_listings("xyzzy zzzznonexistentkeyword qwerty")
    assert results == []


# ── suggest_outfit ─────────────────────────────────────────────────────────────

def test_suggest_outfit_handles_empty_wardrobe(monkeypatch):
    """With an empty wardrobe, the tool still returns useful (general) advice."""
    captured = {}

    def fake_llm(prompt, temperature=0.7):
        captured["prompt"] = prompt
        return "General styling advice: pair it with neutral basics."

    monkeypatch.setattr(tools, "_call_llm", fake_llm)

    new_item = {"title": "Black cropped hoodie", "colors": ["black"],
                "style_tags": ["streetwear"]}
    result = tools.suggest_outfit(new_item, get_empty_wardrobe())

    assert isinstance(result, str) and result.strip()
    # It took the empty-wardrobe path (no closet items embedded in the prompt).
    assert "have not entered any wardrobe" in captured["prompt"].lower() \
        or "not entered any wardrobe" in captured["prompt"].lower()


def test_suggest_outfit_uses_wardrobe_pieces(monkeypatch):
    """With a populated wardrobe, the prompt includes the user's items."""
    captured = {}

    def fake_llm(prompt, temperature=0.7):
        captured["prompt"] = prompt
        return "Outfit: new item + your jeans."

    monkeypatch.setattr(tools, "_call_llm", fake_llm)

    new_item = {"title": "White ribbed tank", "colors": ["white"]}
    result = tools.suggest_outfit(new_item, get_example_wardrobe())

    assert result.strip()
    # A real wardrobe item name should appear in the prompt sent to the LLM.
    assert "jeans" in captured["prompt"].lower()


def test_suggest_outfit_degrades_on_llm_error(monkeypatch):
    """If the LLM call raises, a non-empty fallback string is returned."""
    def boom(prompt, temperature=0.7):
        raise RuntimeError("groq down")

    monkeypatch.setattr(tools, "_call_llm", boom)
    result = tools.suggest_outfit({"title": "Denim jacket"}, get_example_wardrobe())
    assert isinstance(result, str) and result.strip()


# ── create_fit_card ────────────────────────────────────────────────────────────

def test_create_fit_card_handles_empty_outfit(monkeypatch):
    """An empty outfit string returns a descriptive error without calling the LLM."""
    def should_not_run(prompt, temperature=0.7):
        raise AssertionError("LLM should not be called for empty outfit")

    monkeypatch.setattr(tools, "_call_llm", should_not_run)

    for bad in ["", "   ", "\n"]:
        result = tools.create_fit_card(bad, {"title": "Denim jacket"})
        assert isinstance(result, str) and result.strip()
        assert "outfit" in result.lower()


def test_create_fit_card_returns_caption(monkeypatch):
    """A valid outfit produces the LLM caption text."""
    monkeypatch.setattr(
        tools, "_call_llm", lambda prompt, temperature=0.95: "thrifted and thriving ✨"
    )
    new_item = {"title": "Levi's 501", "price": 38.0, "platform": "depop"}
    result = tools.create_fit_card("jeans + white tee + sneakers", new_item)
    assert result == "thrifted and thriving ✨"


def test_create_fit_card_degrades_on_llm_error(monkeypatch):
    """If the LLM call raises, a non-empty fallback caption is returned."""
    def boom(prompt, temperature=0.95):
        raise RuntimeError("groq down")

    monkeypatch.setattr(tools, "_call_llm", boom)
    new_item = {"title": "Levi's 501", "price": 38.0, "platform": "depop"}
    result = tools.create_fit_card("jeans + white tee", new_item)
    assert isinstance(result, str) and result.strip()


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
