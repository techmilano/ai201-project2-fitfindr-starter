"""
tools.py

The three required FitFindr tools. Each tool is a standalone function that
can be called and tested independently before being wired into the agent loop.

Tools:
    search_listings(description, size, max_price)  → list[dict]
    suggest_outfit(new_item, wardrobe)              → str
    create_fit_card(outfit, new_item)               → str
"""

import os
import re

from dotenv import load_dotenv
from groq import Groq

from utils.data_loader import load_listings

load_dotenv()

# Groq chat model used by the LLM-backed tools.
_MODEL = "llama-3.3-70b-versatile"

# Common filler words that carry no relevance signal for keyword matching.
_STOPWORDS = {
    "a", "an", "the", "and", "or", "for", "with", "in", "of", "to", "on",
    "under", "over", "size", "im", "i", "looking", "want", "need", "some",
    "any", "that", "this", "my", "me", "is", "are", "would", "how",
}


# ── Groq client ───────────────────────────────────────────────────────────────

def _get_groq_client():
    """Initialize and return a Groq client using GROQ_API_KEY from .env."""
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        raise ValueError(
            "GROQ_API_KEY not set. Add it to a .env file in the project root."
        )
    return Groq(api_key=api_key)


def _call_llm(prompt: str, temperature: float = 0.7) -> str:
    """
    Send a single user prompt to the Groq chat model and return the text.

    Raises on failure — callers are responsible for wrapping this in try/except
    and returning a useful fallback string instead of crashing.
    """
    client = _get_groq_client()
    response = client.chat.completions.create(
        model=_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=temperature,
    )
    return (response.choices[0].message.content or "").strip()


# ── relevance + filter helpers ────────────────────────────────────────────────

def _tokenize(text: str) -> set[str]:
    """Lowercase a string and return the set of alphanumeric word tokens."""
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def _keywords(description: str) -> set[str]:
    """Extract meaningful (non-stopword) keyword tokens from a query string."""
    return {t for t in _tokenize(description) if t not in _STOPWORDS}


def _listing_tokens(listing: dict) -> set[str]:
    """
    Build the searchable token set for a listing from its title, description,
    category, style_tags, colors, and brand.
    """
    parts: list[str] = [
        listing.get("title", ""),
        listing.get("description", ""),
        listing.get("category", ""),
        listing.get("brand") or "",
    ]
    parts.extend(listing.get("style_tags", []) or [])
    parts.extend(listing.get("colors", []) or [])
    return _tokenize(" ".join(parts))


def _size_matches(query_size: str, listing_size: str) -> bool:
    """
    Case-insensitive, format-tolerant size match.

    Listing sizes vary in format ("M", "S/M", "W30 L30", "US 8"), so the query
    size matches if it equals the listing size, appears as one of its parts
    (split on '/' and whitespace), or is a substring of it.
    """
    q = query_size.strip().lower()
    if not q:
        return True
    listing = listing_size.strip().lower()
    if q == listing:
        return True
    parts = re.split(r"[\s/]+", listing)
    if q in parts:
        return True
    return q in listing


# ── Tool 1: search_listings ───────────────────────────────────────────────────

def search_listings(
    description: str,
    size: str | None = None,
    max_price: float | None = None,
) -> list[dict]:
    """
    Search the mock listings dataset for items matching the description,
    optional size, and optional price ceiling.

    Returns a list of matching listing dicts sorted by relevance (best first),
    or an empty list if nothing matches. Never raises.
    """
    listings = load_listings()
    keywords = _keywords(description or "")

    scored: list[tuple[int, dict]] = []
    for listing in listings:
        # Price filter (inclusive ceiling).
        if max_price is not None and listing.get("price", 0) > max_price:
            continue
        # Size filter (format-tolerant).
        if size is not None and not _size_matches(size, listing.get("size", "")):
            continue
        # Relevance: number of distinct query keywords found in the listing.
        score = len(keywords & _listing_tokens(listing))
        if score == 0:
            continue
        scored.append((score, listing))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [listing for _, listing in scored]


# ── Tool 2: suggest_outfit ────────────────────────────────────────────────────

def _format_item(item: dict) -> str:
    """Render a listing/wardrobe item as a compact human-readable line."""
    name = item.get("title") or item.get("name") or "item"
    colors = ", ".join(item.get("colors", []) or [])
    tags = ", ".join(item.get("style_tags", []) or [])
    bits = [name]
    if colors:
        bits.append(f"colors: {colors}")
    if tags:
        bits.append(f"style: {tags}")
    notes = item.get("notes")
    if notes:
        bits.append(f"notes: {notes}")
    return " — ".join(bits)


def suggest_outfit(new_item: dict, wardrobe: dict) -> str:
    """
    Given a thrifted item and the user's wardrobe, suggest 1–2 complete outfits.

    If the wardrobe is empty, returns general styling advice instead. Always
    returns a non-empty string; returns a fallback message on LLM failure.
    """
    item_desc = _format_item(new_item)
    items = (wardrobe or {}).get("items", []) or []

    if not items:
        prompt = (
            "You are a thoughtful personal stylist. A shopper is considering "
            f"buying this secondhand item:\n  {item_desc}\n\n"
            "They have not entered any wardrobe items yet. Give general styling "
            "advice for this piece: what kinds of tops/bottoms/shoes pair well "
            "with it, what colors complement it, and what vibe or occasion it "
            "suits. Keep it to 2-3 short paragraphs and be specific."
        )
    else:
        closet = "\n".join(f"  - {_format_item(i)}" for i in items)
        prompt = (
            "You are a thoughtful personal stylist. A shopper is considering "
            f"buying this secondhand item:\n  {item_desc}\n\n"
            f"Here is what they already own:\n{closet}\n\n"
            "Suggest 1-2 complete outfits that pair the new item with specific "
            "pieces from their wardrobe. Refer to the wardrobe pieces by name, "
            "and briefly explain why each combination works. Keep it concise."
        )

    try:
        result = _call_llm(prompt, temperature=0.7)
        if result:
            return result
        raise ValueError("empty response")
    except Exception as exc:  # noqa: BLE001 — degrade gracefully, never crash
        return (
            f"Couldn't generate an outfit suggestion right now ({exc}). "
            f"As a starting point, build an outfit around the {item_desc} and "
            "balance its proportions with complementary basics."
        )


# ── Tool 3: create_fit_card ───────────────────────────────────────────────────

def create_fit_card(outfit: str, new_item: dict) -> str:
    """
    Generate a short, shareable outfit caption for the thrifted find.

    Returns a descriptive error string if `outfit` is empty/whitespace, and a
    fallback message on LLM failure — never raises.
    """
    if not outfit or not outfit.strip():
        return (
            "Can't create a fit card — no outfit suggestion was provided. "
            "Generate an outfit with suggest_outfit() first."
        )

    name = new_item.get("title") or new_item.get("name") or "this piece"
    price = new_item.get("price")
    platform = new_item.get("platform") or "a resale app"
    price_str = f"${price:.0f}" if isinstance(price, (int, float)) else "a steal"

    prompt = (
        "Write a short, fun social-media caption (Instagram/TikTok OOTD style) "
        "for a thrifted outfit. 2-4 sentences, casual and authentic — like a "
        "real person posting their fit, not a product description.\n\n"
        f"The standout piece: {name} (found for {price_str} on {platform}).\n"
        f"The outfit: {outfit}\n\n"
        "Mention the item name, price, and platform naturally — once each. "
        "Capture the vibe in specific terms. Return only the caption text."
    )

    try:
        # Higher temperature so captions vary across runs.
        result = _call_llm(prompt, temperature=0.95)
        if result:
            return result
        raise ValueError("empty response")
    except Exception as exc:  # noqa: BLE001 — degrade gracefully, never crash
        return (
            f"Couldn't generate a fit card right now ({exc}). "
            f"Found this {name} for {price_str} on {platform} — styled it up and "
            "honestly obsessed. ✨"
        )
