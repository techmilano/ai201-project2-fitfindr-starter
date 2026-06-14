"""
Tests for the Gradio query handler in app.py.

`run_agent` is monkeypatched at the app module level so these run offline and
each test can drive a specific branch of handle_query deterministically.
"""

import pytest

import app
from utils.data_loader import get_empty_wardrobe, get_example_wardrobe


def _ok_session():
    """A successful session dict (error is None, all output fields set)."""
    return {
        "selected_item": {
            "title": "Y2K Baby Tee — Butterfly Print",
            "price": 18.0,
            "platform": "depop",
            "condition": "excellent",
            "size": "S/M",
            "brand": None,
            "colors": ["white", "pink", "purple"],
            "description": "Super cute early 2000s baby tee.",
        },
        "outfit_suggestion": "Pair it with baggy jeans and chunky sneakers.",
        "fit_card": "thrifted and thriving ✨",
        "error": None,
    }


# ── empty-query guard ───────────────────────────────────────────────────────────

def test_handle_query_empty_returns_prompt(monkeypatch):
    """Empty/whitespace query returns the prompt without calling run_agent."""
    def must_not_run(*args, **kwargs):
        raise AssertionError("run_agent should not be called for an empty query")

    monkeypatch.setattr(app, "run_agent", must_not_run)

    for blank in ["", "   ", "\n\t"]:
        result = app.handle_query(blank, "Example wardrobe")
        assert result == ("Please enter what you are looking for.", "", "")


# ── wardrobe selection ──────────────────────────────────────────────────────────

def test_handle_query_selects_example_wardrobe(monkeypatch):
    captured = {}
    monkeypatch.setattr(app, "run_agent",
                        lambda q, w: (captured.update(wardrobe=w), _ok_session())[1])

    app.handle_query("vintage tee", "Example wardrobe")
    assert captured["wardrobe"] == get_example_wardrobe()


def test_handle_query_selects_empty_wardrobe(monkeypatch):
    captured = {}
    monkeypatch.setattr(app, "run_agent",
                        lambda q, w: (captured.update(wardrobe=w), _ok_session())[1])

    app.handle_query("vintage tee", "Empty wardrobe (new user)")
    assert captured["wardrobe"] == get_empty_wardrobe()


# ── error path ──────────────────────────────────────────────────────────────────

def test_handle_query_error_goes_to_first_panel(monkeypatch):
    """When the session has an error, it fills panel 1 and blanks the rest."""
    err_session = {"error": "No listings matched.", "selected_item": None,
                   "outfit_suggestion": None, "fit_card": None}
    monkeypatch.setattr(app, "run_agent", lambda q, w: err_session)

    panel1, panel2, panel3 = app.handle_query("designer ballgown size XXS under $5",
                                              "Example wardrobe")
    assert panel1 == "No listings matched."
    assert panel2 == ""
    assert panel3 == ""


# ── happy path ──────────────────────────────────────────────────────────────────

def test_handle_query_happy_path_formats_listing(monkeypatch):
    """Successful session → formatted listing + outfit + fit card."""
    monkeypatch.setattr(app, "run_agent", lambda q, w: _ok_session())

    listing, outfit, card = app.handle_query("vintage graphic tee under $30, size M",
                                             "Example wardrobe")

    # All required listing fields appear in the formatted text.
    assert "Y2K Baby Tee — Butterfly Print" in listing
    assert "$18.00" in listing
    assert "depop" in listing
    assert "excellent" in listing
    assert "S/M" in listing
    assert "Unbranded" in listing           # None brand → friendly fallback
    assert "white, pink, purple" in listing
    assert "Super cute early 2000s baby tee." in listing

    assert outfit == "Pair it with baggy jeans and chunky sneakers."
    assert card == "thrifted and thriving ✨"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
