"""Integration tests for MARE .avif / .aicc import and export via mare_core."""

from __future__ import annotations

import hashlib
import io
import json
import zipfile

import pytest
from PIL import Image

mare_core = pytest.importorskip("mare_core")

from src.character.card_parser import ParsedCard, parse_card_png  # noqa: E402
from src.character.mare_bridge import (  # noqa: E402
    export_character_mare_avif,
    parse_aicc_bundle,
    parse_mare_avif,
)


def _make_png(color: tuple[int, int, int] = (80, 120, 200)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color).save(buf, format="PNG")
    return buf.getvalue()


def test_mare_avif_roundtrip_and_st_downgrade() -> None:
    card = ParsedCard(
        name="Nora Finch",
        description="A calm harbor archivist.",
        personality="- Careful: Double-checks every ledger.\n- Wry: Dry humor.",
        first_message="Good evening, {{user}}.",
        scenario="A rainy coastal library.",
        example_dialogues="<START>\n{{user}}: Hi\n{{char}}: Welcome back.",
        tags=["Mystery", "Slice of Life"],
        species="Human",
        gender="female",
        age="26",
        creator="synth-author",
        creator_notes="Synthetic integration test card.",
        character_book={
            "entries": [{"keys": ["archive"], "content": "Old stone hall.", "enabled": True}]
        },
    )

    avif_bytes = export_character_mare_avif(card, _make_png())
    verified = mare_core.verify_avif(avif_bytes)
    assert verified["hash_valid"] is True
    assert verified["assets_valid"] is True

    parsed, avatar_avif = parse_mare_avif(avif_bytes)
    assert parsed.name == "Nora Finch"
    assert parsed.spec == "mare"
    assert parsed.species == "Human"
    assert parsed.gender == "female"
    assert parsed.age == "26"
    assert parsed.first_message == "Good evening, {{user}}."
    assert parsed.character_book["entries"][0]["content"] == "Old stone hall."
    assert avatar_avif is not None
    assert Image.open(io.BytesIO(avatar_avif)).size == (64, 64)

    # SillyTavern V2/V3 PNG downgrade from MARE .avif preserves dual chunks.
    st_png = mare_core.export_avif_to_tavern_png(avif_bytes, _make_png((20, 20, 30)))
    assert b"chara\x00" in st_png and b"ccv3\x00" in st_png
    st_parsed = parse_card_png(st_png)
    assert st_parsed.name == "Nora"
    assert "Good evening, {{user}}." in st_parsed.first_message


def test_mare_avif_rejects_tampered_bytes() -> None:
    avif_bytes = bytearray(export_character_mare_avif(ParsedCard(name="Test"), _make_png()))
    # Flip a byte in the trailing compressed payload.
    avif_bytes[-4] ^= 0xFF
    with pytest.raises(ValueError, match="Invalid MARE .avif"):
        parse_mare_avif(bytes(avif_bytes))


def test_aicc_bundle_import_via_mare_core() -> None:
    aicc_payload = json.dumps(
        {
            "spec": "aicc_card",
            "spec_version": "1.0",
            "id": "00000000-0000-4000-8000-000000000001",
            "aicc_id": "00000000-0000-4000-8000-000000000002",
            "data": {
                "name": "Iris Cole",
                "general_description": "{{char}} is a 24-year-old botanist.",
                "appearance": "Short curls and round glasses. 165 cm tall.",
                "personality": {
                    "core": "Warm and curious.",
                    "behavior_rules": ["- Never rush {{user}}."],
                    "speech_style": {"tone": "Gentle and precise."},
                },
                "background_history": "Grew up near alpine greenhouses.",
                "world_setting_context": "A sunlit conservatory.",
                "dialogue": {"greetings": ["Hello, {{user}}."], "dialogue_examples": []},
                "prompts": {
                    "system_prompt": "",
                    "post_history_instructions": "",
                    "depth_prompt": {"text": "Stay gentle.", "depth": 4, "role": "system"},
                },
                "world": {
                    "worldbook_name": "Conservatory",
                    "worldbook_entries": [
                        {"id": 1, "keys": ["fern"], "content": "Rare specimen.", "enabled": True}
                    ],
                },
                "metadata": {
                    "char_ui_name": "Iris",
                    "creator": "synth",
                    "notes": "Test note.",
                    "version": "1.0",
                    "tags": ["Slice of Life"],
                },
                "generators": [],
            },
        }
    ).encode("utf-8")
    digest = hashlib.sha256(aicc_payload).hexdigest()
    manifest = json.dumps(
        {
            "aicc_bundle": 1,
            "kind": "card",
            "name": "Iris Cole",
            "app": {"name": "Test Forge", "version": "1.0"},
            "cards": [{"slug": "iris", "name": "Iris Cole", "primary": True}],
            "integrity": {"alg": "sha256", "files": {"cards/iris/aicc.json": digest}},
        }
    ).encode("utf-8")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("manifest.json", manifest)
        z.writestr("cards/iris/aicc.json", aicc_payload)

    parsed = parse_aicc_bundle(buf.getvalue(), source_label="iris.aicc")
    assert parsed.name == "Iris Cole"
    assert parsed.age == "24"
    assert "Conservatory" in parsed.description or "165 cm" in parsed.description
    assert parsed.extensions["depth_prompt"]["depth"] == 4
