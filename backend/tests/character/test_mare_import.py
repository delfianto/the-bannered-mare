"""Integration tests for MARE .avif / .aicc import and export via mare_core."""

from __future__ import annotations

import hashlib
import io
import json
import zipfile

import pytest
from PIL import Image

mare_core = pytest.importorskip("mare_core")

from fastapi.testclient import TestClient  # noqa: E402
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


def test_mare_api_build_inspect_compile_and_import(client: TestClient) -> None:
    draft = {
        "display_name": "Elena Ward",
        "reference_token": "Elena",
        "species": "Human",
        "gender": "female",
        "age": "29",
        "description": "A watchmaker who repairs astronomical clocks.",
        "personality": [{"trait": "Patient", "detail": "Works methodically."}],
        "behavior_rules": [{"rule": "Never interrupt {user} mid-sentence."}],
        "greetings": ["The brass chime settles as {user} steps inside."],
        "tags": ["mystery", "slice of life"],
        "creator": "synth-builder",
    }

    # 1. Validate draft without saving.
    val_resp = client.post("/api/characters/mare/validate", json=draft)
    assert val_resp.status_code == 200
    val_data = val_resp.json()
    assert val_data["source_kind"] == "mare-json"
    assert val_data["lint"]["error_count"] == 0
    assert val_data["fields"]["display_name"] == "Elena Ward"
    assert val_data["fields"]["personality_facet_count"] == 1
    assert val_data["tokens"]["total_all"] > 0

    # 2. Build raw folder ZIP, single YAML, and compiled AVIF.
    zip_resp = client.post(
        "/api/characters/mare/build",
        data={"payload": json.dumps(draft), "output_format": "zip"},
        files={"avatar": ("avatar.png", _make_png((90, 60, 120)), "image/png")},
    )
    assert zip_resp.status_code == 200
    assert zip_resp.headers["content-type"].startswith("application/zip")
    zip_bytes = zip_resp.content

    yaml_resp = client.post(
        "/api/characters/mare/build",
        data={"payload": json.dumps(draft), "output_format": "yaml"},
    )
    assert yaml_resp.status_code == 200
    assert "display_name: Elena Ward" in yaml_resp.text

    avif_resp = client.post(
        "/api/characters/mare/build",
        data={"payload": json.dumps(draft), "output_format": "avif"},
        files={"avatar": ("avatar.png", _make_png((90, 60, 120)), "image/png")},
    )
    assert avif_resp.status_code == 200
    assert avif_resp.headers["content-type"].startswith("image/avif")
    avif_bytes = avif_resp.content

    # 3. Inspect raw folder ZIP (read-only) and compiled AVIF (read-only).
    inspect_zip = client.post(
        "/api/characters/inspect",
        files={"file": ("elena-ward.zip", zip_bytes, "application/zip")},
    )
    assert inspect_zip.status_code == 200
    iz = inspect_zip.json()
    assert iz["source_kind"] == "mare-dir"
    assert iz["container"]["image_count"] == 1
    assert iz["lint"]["error_count"] == 0

    inspect_avif = client.post(
        "/api/characters/inspect",
        files={"file": ("elena-ward.avif", avif_bytes, "image/avif")},
    )
    assert inspect_avif.status_code == 200
    ia = inspect_avif.json()
    assert ia["source_kind"] == "mare-avif"
    assert ia["integrity"]["hash_valid"] is True
    assert ia["integrity"]["assets_valid"] is True
    assert ia["container"]["compression_ratio"] is not None

    # 4. Inspect uploaded raw folder as multiple files.
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        folder_files = [
            ("files", (name, zf.read(name), "application/octet-stream"))
            for name in zf.namelist()
            if not name.endswith("/")
        ]
    inspect_dir = client.post("/api/characters/inspect-folder", files=folder_files)
    assert inspect_dir.status_code == 200
    assert inspect_dir.json()["source_kind"] == "mare-dir"

    # 5. Compile raw folder ZIP and multi-file folder into AVIF.
    compile_zip = client.post(
        "/api/characters/compile",
        files={"file": ("elena-ward.zip", zip_bytes, "application/zip")},
    )
    assert compile_zip.status_code == 200
    assert mare_core.verify_avif(compile_zip.content)["hash_valid"] is True

    compile_dir = client.post("/api/characters/compile-folder", files=folder_files)
    assert compile_dir.status_code == 200
    assert mare_core.verify_avif(compile_dir.content)["assets_valid"] is True

    # 6. Import raw folder ZIP, multi-file folder, and compiled AVIF into DB.
    imp_zip = client.post(
        "/api/characters/import",
        files={"file": ("elena-ward.zip", zip_bytes, "application/zip")},
    )
    assert imp_zip.status_code == 201
    assert imp_zip.json()["name"] == "Elena Ward"

    imp_dir = client.post("/api/characters/import-folder", files=folder_files)
    assert imp_dir.status_code == 201
    assert imp_dir.json()["name"] == "Elena Ward"

    imp_avif = client.post(
        "/api/characters/import",
        files={"file": ("elena-ward.avif", avif_bytes, "image/avif")},
    )
    assert imp_avif.status_code == 201
    assert imp_avif.json()["name"] == "Elena Ward"
    assert imp_avif.json()["avatar"] is not None

    # 7. Inspect ST PNG card without importing.
    st_png = mare_core.export_avif_to_tavern_png(avif_bytes, _make_png((20, 40, 80)))
    inspect_st = client.post(
        "/api/characters/inspect",
        files={"file": ("elena.png", st_png, "image/png")},
    )
    assert inspect_st.status_code == 200
    ist = inspect_st.json()
    assert ist["source_kind"] == "tavern-png"
    assert ist["raw_source"] is not None
    assert len(ist["container"]["png_chunks"]) == 2
