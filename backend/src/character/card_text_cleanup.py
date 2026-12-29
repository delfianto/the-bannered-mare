"""Text cleanup helpers for imported character card fields."""

import re
from dataclasses import fields

from src.character.card_types import ParsedCard

# Card creators mix typewriter tools (straight quotes) and rich editors like Word/
# Google Docs (auto-curled quotes) -- often within the same field of the same card
# -- so imported text ends up with both conventions for what should read as one
# character. Folding to ASCII keeps exact-match consumers (lore keyword triggers,
# search) from missing a hit because of a typographic quote mismatch.
_SMART_QUOTE_TRANSLATION = str.maketrans(
    {
        "‘": "'",  # left single quotation mark
        "’": "'",  # right single quotation mark
        "“": '"',  # left double quotation mark
        "”": '"',  # right double quotation mark
    }
)


def normalize_smart_quotes(text: str) -> str:
    """Fold Unicode "smart" quotes to their ASCII equivalents."""
    return text.translate(_SMART_QUOTE_TRANSLATION)


def normalize_card_quotes(card: ParsedCard) -> ParsedCard:
    """Apply ``normalize_smart_quotes`` to every string/string-list field on a card.

    ``extensions`` and ``character_book`` are left untouched -- they're structured
    data (and the lore domain owns normalizing ``character_book`` prose if needed).
    """
    for f in fields(card):
        value = getattr(card, f.name)
        if isinstance(value, str):
            setattr(card, f.name, normalize_smart_quotes(value))
        elif isinstance(value, list) and value and isinstance(value[0], str):
            setattr(card, f.name, [normalize_smart_quotes(v) for v in value])
    return card


# The "character sheet" fields (personality/description) are frequently authored as
# bullet lists -- "- Trait: ...". Two problems recur: some editors/exports flatten the
# line breaks into runs of spaces ("...her.       - Daydreamer: ..."), collapsing the
# list into one unreadable blob; and once the text is stored as prose the leading "- "
# marker earns nothing. We rewrite such a list into blank-line-separated paragraphs (one
# per item, marker dropped), which reads cleanly no matter how the source mangled its
# whitespace. Only a field that *starts* with a marker is touched, so ordinary prose --
# and stray mid-sentence dashes -- is left alone.
_BULLET_MARKERS = "-*•"
# An item boundary is a marker sitting at a real break: after a newline (ordinary markdown
# list, indent tolerated) or after a run of 2+ spaces/tabs (the flattened case). A single
# space before the marker is deliberately NOT a boundary -- it's indistinguishable from a
# prose dash ("she paused - then left").
_BULLET_ITEM_BOUNDARY = re.compile(rf"(?:\n[^\S\n]*|[^\S\n]{{2,}})[{_BULLET_MARKERS}][^\S\n]+")
_LEADING_BULLET = re.compile(rf"^\s*[{_BULLET_MARKERS}][^\S\n]+")


def normalize_bullet_list(text: str) -> str:
    """Rewrite a bullet-listed field into blank-line-separated paragraphs.

    A field that *starts* with a bullet marker (``-``/``*``/``•``) is split into items on
    marker boundaries; each item's marker is dropped, its internal whitespace runs are
    collapsed to single spaces, and the items are rejoined with a blank line between them.
    Text that doesn't start with a marker is returned unchanged.
    """
    if not _LEADING_BULLET.match(text):
        return text
    body = _LEADING_BULLET.sub("", text, count=1)
    items = (" ".join(item.split()) for item in _BULLET_ITEM_BOUNDARY.split(body))
    return "\n\n".join(item for item in items if item)


# Only the character-sheet fields carry these bullet lists; narrative fields (first_message,
# example_dialogues) can legitimately open with an emphasis "*" and are left alone.
_BULLET_LIST_FIELDS = ("description", "personality")


def normalize_card_bullets(card: ParsedCard) -> ParsedCard:
    """Apply ``normalize_bullet_list`` to a card's character-sheet text fields."""
    for name in _BULLET_LIST_FIELDS:
        setattr(card, name, normalize_bullet_list(getattr(card, name)))
    return card


def split_example_dialogues(mes_example: str) -> list[str]:
    """Split a TavernCard ``mes_example`` string into individual example blocks.

    Cards store example chats as one freeform string with each example delimited
    by a ``<START>`` marker (SillyTavern convention). We return one entry per
    non-empty block with the marker stripped; a card with no markers becomes a
    single block, and empty/whitespace-only blocks (e.g. a bare ``<START>``
    template) are dropped so they don't become bogus example dialogues.
    """
    if not mes_example or not mes_example.strip():
        return []
    parts = re.split(r"<START>", mes_example, flags=re.IGNORECASE)
    return [block for part in parts if (block := part.strip())]
