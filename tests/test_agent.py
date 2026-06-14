"""
Tests for the FitFindr planning loop in agent.py.

`parse_query` is a pure regex helper and is tested directly. `run_agent` is
tested with the three tools (search_listings, suggest_outfit, create_fit_card)
monkeypatched at the agent module level, so these run offline and don't need a
real API key — and so each test can drive a specific branch deterministically.
"""

import pytest

import agent
from utils.data_loader import get_example_wardrobe, get_empty_wardrobe


# ── parse_query ────────────────────────────────────────────────────────────────

def test_parse_query_price_and_size():
    parsed = agent.parse_query("looking for a vintage graphic tee under $30, size M")
    assert parsed["max_price"] == 30.0
    assert parsed["size"] == "M"
    assert "vintage graphic tee" in parsed["description"]


def test_parse_query_numeric_shoe_size():
    parsed = agent.parse_query("black combat boots size 8")
    assert parsed["size"] == "8"
    assert parsed["max_price"] is None
    assert "combat boots" in parsed["description"]


def test_parse_query_word_size_and_dollars():
    parsed = agent.parse_query("a medium oversized sweater less than 50 dollars")
    assert parsed["size"] == "M"          # "medium" → letter code
    assert parsed["max_price"] == 50.0
    assert "dollars" not in parsed["description"]


def test_parse_query_no_filters():
    parsed = agent.parse_query("flowy midi skirt")
    assert parsed["size"] is None
    assert parsed["max_price"] is None
    assert parsed["description"] == "flowy midi skirt"


# ── run_agent: happy path ───────────────────────────────────────────────────────

def _fake_listing():
    return {"id": "lst_x", "title": "Y2K Baby Tee", "price": 18.0,
            "platform": "depop", "size": "S/M"}


def test_run_agent_happy_path(monkeypatch):
    """Full pipeline succeeds: all output fields populated, error stays None."""
    calls = []
    monkeypatch.setattr(agent, "search_listings",
                        lambda d, s, p: (calls.append("search"), [_fake_listing()])[1])
    monkeypatch.setattr(agent, "suggest_outfit",
                        lambda item, wardrobe: (calls.append("outfit"), "tee + jeans")[1])
    monkeypatch.setattr(agent, "create_fit_card",
                        lambda outfit, item: (calls.append("card"), "thrifted ✨")[1])

    session = agent.run_agent("vintage graphic tee under $30", get_example_wardrobe())

    assert session["error"] is None
    assert session["parsed"]["max_price"] == 30.0
    assert session["selected_item"]["title"] == "Y2K Baby Tee"
    assert session["outfit_suggestion"] == "tee + jeans"
    assert session["fit_card"] == "thrifted ✨"
    assert calls == ["search", "outfit", "card"]


def test_run_agent_selects_top_result(monkeypatch):
    """selected_item is the first (top-ranked) search result."""
    top = {"title": "Top match", "price": 10.0}
    second = {"title": "Second", "price": 12.0}
    monkeypatch.setattr(agent, "search_listings", lambda d, s, p: [top, second])
    monkeypatch.setattr(agent, "suggest_outfit", lambda item, w: "outfit")
    monkeypatch.setattr(agent, "create_fit_card", lambda o, item: "card")

    session = agent.run_agent("anything", get_example_wardrobe())
    assert session["selected_item"] is top


# ── run_agent: early-return branches ────────────────────────────────────────────

def test_run_agent_no_results_returns_early(monkeypatch):
    """Empty search → error set, and suggest_outfit/create_fit_card never run."""
    monkeypatch.setattr(agent, "search_listings", lambda d, s, p: [])

    def must_not_run(*args, **kwargs):
        raise AssertionError("should not be called when search returns []")

    monkeypatch.setattr(agent, "suggest_outfit", must_not_run)
    monkeypatch.setattr(agent, "create_fit_card", must_not_run)

    session = agent.run_agent("designer ballgown size XXS under $5",
                              get_example_wardrobe())

    assert session["error"] is not None
    assert session["selected_item"] is None
    assert session["outfit_suggestion"] is None
    assert session["fit_card"] is None


def test_run_agent_empty_outfit_returns_early(monkeypatch):
    """Empty outfit suggestion → error set, and create_fit_card never runs."""
    monkeypatch.setattr(agent, "search_listings", lambda d, s, p: [_fake_listing()])
    monkeypatch.setattr(agent, "suggest_outfit", lambda item, w: "   ")

    def must_not_run(*args, **kwargs):
        raise AssertionError("should not be called when outfit is empty")

    monkeypatch.setattr(agent, "create_fit_card", must_not_run)

    session = agent.run_agent("vintage tee", get_example_wardrobe())

    assert session["error"] is not None
    assert session["selected_item"] is not None   # a listing was found
    assert session["fit_card"] is None


def test_run_agent_empty_wardrobe_still_completes(monkeypatch):
    """An empty wardrobe is fine — the loop completes (suggest_outfit handles it)."""
    monkeypatch.setattr(agent, "search_listings", lambda d, s, p: [_fake_listing()])
    monkeypatch.setattr(agent, "suggest_outfit", lambda item, w: "general advice")
    monkeypatch.setattr(agent, "create_fit_card", lambda o, item: "card")

    session = agent.run_agent("vintage tee", get_empty_wardrobe())
    assert session["error"] is None
    assert session["outfit_suggestion"] == "general advice"
    assert session["fit_card"] == "card"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
