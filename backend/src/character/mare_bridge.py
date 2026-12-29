"""Bridge between The Bannered Mare and the Rust ``mare_core`` PyO3 wheel.

All HEIF/AVIF box parsing, zstd compression, RFC 8785 (JCS) integrity checks,
inspection reports, and MARE 1.0 <-> TavernCard conversion live in ``mare-core``
(Rust); this module only adapts results to/from ``ParsedCard`` and API payloads.
"""

from __future__ import annotations

import io
import json
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from PIL import Image

from src.character.card_parser import ParsedCard, card_to_v2_dict
from src.character.mare_builder import (
    MareBuildFormat,
    build_mare_artifact,
    build_mare_card_dict,
    stage_uploaded_files,
    stage_zip_folder,
)
from src.core.exceptions import ValidationError


def _load_mare_core() -> Any | None:
    try:
        import mare_core  # type: ignore[import-not-found]
    except ImportError:
        return None
    return mare_core


def _require_mare_core() -> Any:
    mc = _load_mare_core()
    if mc is None:
        raise ValidationError(
            "MARE .avif/.aicc support requires the 'mare-core' wheel to be installed."
        )
    return mc


def has_mare_core() -> bool:
    """Return True when the Rust ``mare_core`` wheel is importable."""
    return _load_mare_core() is not None


def _first_ext_value(exts: dict[str, Any], key: str, *, include_personal: bool = True) -> str:
    bm_ext = exts.get("bannered_mare") or {}
    cp_ext = (exts.get("chara_personal_details") or {}) if include_personal else {}
    return str(bm_ext.get(key) or exts.get(key) or cp_ext.get(key) or "")


def _extract_attributes(
    mare_card: dict[str, Any], extensions: dict[str, Any]
) -> tuple[str, str, str, str]:
    attrs = mare_card.get("attributes") or {}
    species_obj = attrs.get("species") or {}
    species = str(species_obj.get("value") or "") or _first_ext_value(extensions, "species")

    gender_obj = attrs.get("gender") or {}
    gender_val = str(gender_obj.get("value") or "") or _first_ext_value(extensions, "gender")
    custom_gender = str(gender_obj.get("custom") or "") or _first_ext_value(
        extensions, "custom_gender", include_personal=False
    )

    age_obj = attrs.get("age") or {}
    age_val = age_obj.get("value")
    age = (
        str(age_val)
        if age_val is not None
        else str(age_obj.get("descriptor") or "") or _first_ext_value(extensions, "age")
    )
    return species, gender_val, custom_gender, age


def mare_dict_to_parsed_card(mare_card: dict[str, Any], mare_core: Any = None) -> ParsedCard:
    """Convert a MARE 1.0 card dict into a ``ParsedCard`` using ``mare_core`` export."""
    mc = mare_core or _require_mare_core()
    v3_doc = json.loads(mc.export_tavern_json(json.dumps(mare_card), v3=True))
    data = v3_doc.get("data", {})
    extensions = dict(data.get("extensions") or {})
    identity = mare_card.get("identity") or {}
    species, gender, custom_gender, age = _extract_attributes(mare_card, extensions)

    display_name = str(identity.get("display_name") or data.get("name") or "Unknown")
    return ParsedCard(
        name=display_name,
        description=str(data.get("description") or ""),
        personality=str(data.get("personality") or ""),
        first_message=str(data.get("first_mes") or ""),
        example_dialogues=str(data.get("mes_example") or ""),
        scenario=str(data.get("scenario") or ""),
        system_prompt=str(data.get("system_prompt") or ""),
        post_history_instructions=str(data.get("post_history_instructions") or ""),
        creator_notes=str(data.get("creator_notes") or ""),
        creator=str(data.get("creator") or ""),
        character_version=str(data.get("character_version") or ""),
        alternate_greetings=list(data.get("alternate_greetings") or []),
        tags=list(data.get("tags") or []),
        extensions=extensions,
        character_book=dict(data.get("character_book") or {}),
        species=species,
        gender=gender,
        custom_gender=custom_gender,
        age=age,
        spec="mare",
        spec_version=str(mare_card.get("spec_version") or "1.0.0"),
    )


def _merge_raw_book_meta(parsed: ParsedCard, raw_doc: dict[str, Any] | None) -> ParsedCard:
    if not raw_doc or not parsed.character_book:
        return parsed
    data = raw_doc.get("data") if isinstance(raw_doc.get("data"), dict) else raw_doc
    raw_book = data.get("character_book") if isinstance(data, dict) else None
    if not isinstance(raw_book, dict):
        return parsed
    for key in ("name", "description"):
        if raw_book.get(key) and not parsed.character_book.get(key):
            parsed.character_book[key] = raw_book[key]
    return parsed


def parse_tavern_png_via_mare(png_bytes: bytes, source_label: str | None = None) -> ParsedCard:
    """Import a TavernCard V1/V2/V3 PNG via ``mare_core`` into a ``ParsedCard``."""
    import base64

    from src.character.card_parser import _read_png_text_chunks

    mc = _require_mare_core()
    imported = mc.import_tavern_png(png_bytes, source_label=source_label)
    parsed = mare_dict_to_parsed_card(imported["card"], mc)
    if parsed.character_book:
        chunks = _read_png_text_chunks(png_bytes)
        raw_b64 = chunks.get("ccv3") or chunks.get("chara")
        if raw_b64:
            raw_doc = json.loads(base64.b64decode(raw_b64).decode("utf-8"))
            parsed = _merge_raw_book_meta(parsed, raw_doc)
    return parsed


def parse_tavern_json_via_mare(json_bytes: bytes, source_label: str | None = None) -> ParsedCard:
    """Import a TavernCard V1/V2/V3 JSON payload via ``mare_core`` into a ``ParsedCard``."""
    mc = _require_mare_core()
    imported = mc.import_tavern_json(json_bytes, source_label=source_label)
    parsed = mare_dict_to_parsed_card(imported["card"], mc)
    if parsed.character_book:
        raw_doc = json.loads(json_bytes.decode("utf-8"))
        parsed = _merge_raw_book_meta(parsed, raw_doc)
    return parsed


def parse_mare_avif(avif_bytes: bytes) -> tuple[ParsedCard, bytes | None]:
    """Verify and unpack a compiled MARE ``.avif`` card into ``(ParsedCard, avatar_avif)``."""
    mc = _require_mare_core()
    try:
        mc.verify_avif(avif_bytes)
        unpacked = mc.unpack_avif(avif_bytes)
        mare_card: dict[str, Any] = unpacked["card"]
        parsed = mare_dict_to_parsed_card(mare_card, mc)
        img_ids: list[int] = unpacked.get("image_item_ids") or []
        avatar = mc.extract_image_avif(avif_bytes, img_ids[0]) if img_ids else None
    except ValueError as exc:
        raise ValueError(f"Invalid MARE .avif card: {exc}") from exc
    return parsed, avatar


def parse_aicc_bundle(bundle_bytes: bytes, source_label: str | None = None) -> ParsedCard:
    """Import a native ``.aicc`` ZIP bundle via ``mare_core`` into a ``ParsedCard``."""
    mc = _require_mare_core()
    try:
        imported = mc.import_aicc_bundle(bundle_bytes, source_label=source_label)
        return mare_dict_to_parsed_card(imported["card"], mc)
    except ValueError as exc:
        raise ValueError(f"Invalid .aicc bundle: {exc}") from exc


def compile_zip_folder(
    zip_bytes: bytes,
    *,
    signing_key: str | None = None,
    slim: bool = False,
    allow_errors: bool = False,
) -> bytes:
    """Compile a raw MARE folder packaged as ``.zip`` into a self-contained ``.avif``."""
    mc = _require_mare_core()
    with tempfile.TemporaryDirectory() as tmp:
        card_dir = stage_zip_folder(zip_bytes, Path(tmp))
        return bytes(
            mc.compile_dir(
                str(card_dir),
                key=signing_key,
                slim=slim,
                allow_errors=allow_errors,
            )
        )


def compile_uploaded_folder(
    files: Sequence[tuple[str, bytes]],
    *,
    signing_key: str | None = None,
    slim: bool = False,
    allow_errors: bool = False,
) -> bytes:
    """Compile uploaded raw MARE folder files into a self-contained ``.avif``."""
    mc = _require_mare_core()
    with tempfile.TemporaryDirectory() as tmp:
        card_dir = stage_uploaded_files(files, Path(tmp))
        return bytes(
            mc.compile_dir(
                str(card_dir),
                key=signing_key,
                slim=slim,
                allow_errors=allow_errors,
            )
        )


def inspect_card_bytes(
    data: bytes,
    *,
    source_label: str | None = None,
    public_key: str | None = None,
) -> dict[str, Any]:
    """Deep-inspect a `.avif`, `.aicc`, `.png`, `.json`, `.yaml`, or raw-folder `.zip`."""
    mc = _require_mare_core()
    if source_label and source_label.lower().endswith(".zip"):
        with tempfile.TemporaryDirectory() as tmp:
            card_dir = stage_zip_folder(data, Path(tmp))
            return dict(mc.inspect_dir(str(card_dir), public_key=public_key))
    return dict(mc.inspect_bytes(data, source_label=source_label, public_key=public_key))


def inspect_uploaded_folder(
    files: Sequence[tuple[str, bytes]],
    *,
    public_key: str | None = None,
) -> dict[str, Any]:
    """Deep-inspect uploaded raw MARE folder files without importing or compiling."""
    mc = _require_mare_core()
    with tempfile.TemporaryDirectory() as tmp:
        card_dir = stage_uploaded_files(files, Path(tmp))
        return dict(mc.inspect_dir(str(card_dir), public_key=public_key))


def validate_mare_draft(payload: dict[str, Any]) -> dict[str, Any]:
    """Build an in-memory MARE draft from builder form fields and return its inspection report."""
    mc = _require_mare_core()
    card = build_mare_card_dict(payload)
    raw = json.dumps(card).encode("utf-8")
    return dict(mc.inspect_bytes(raw, source_label="draft.mare.json"))


def build_mare_export(
    payload: dict[str, Any],
    *,
    output_format: MareBuildFormat = "avif",
    avatar_bytes: bytes | None = None,
    extra_images: Sequence[bytes] = (),
    signing_key: str | None = None,
    slim: bool = False,
    allow_errors: bool = False,
) -> tuple[bytes, str, str]:
    """Build a MARE card artifact (`.avif`, `.zip`, `.mare.yaml`, or `.mare.json`)."""
    mc = _require_mare_core()
    return build_mare_artifact(
        payload,
        mc,
        output_format=output_format,
        avatar_bytes=avatar_bytes,
        extra_images=extra_images,
        signing_key=signing_key,
        slim=slim,
        allow_errors=allow_errors,
    )


def _encode_avatar_avif(avatar_bytes: bytes | None) -> bytes:
    if avatar_bytes is not None:
        if (
            len(avatar_bytes) >= 12
            and avatar_bytes[4:8] == b"ftyp"
            and b"avif" in avatar_bytes[:24]
        ):
            return avatar_bytes
        image = Image.open(io.BytesIO(avatar_bytes))
        image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
    else:
        image = Image.new("RGB", (64, 64), (36, 39, 58))
    buf = io.BytesIO()
    image.save(buf, format="AVIF")
    return buf.getvalue()


def _apply_tbm_attributes(mare_card: dict[str, Any], card: ParsedCard) -> None:
    """Carry typed TBM fields into MARE ``attributes`` when prose parsing didn't find them."""
    attrs = mare_card.setdefault("attributes", {})
    if card.species and not attrs.get("species"):
        attrs["species"] = {"value": card.species}
    if card.age and not attrs.get("age"):
        if card.age.isdigit():
            attrs["age"] = {"value": int(card.age)}
        else:
            attrs["age"] = {"descriptor": card.age}
    if card.gender and not attrs.get("gender"):
        g = card.gender.strip().lower()
        if g in {"male", "female", "non-binary"}:
            attrs["gender"] = {"value": g}
        else:
            attrs["gender"] = {"value": "other", "custom": card.custom_gender or card.gender}


def export_character_mare_avif(card: ParsedCard, avatar_bytes: bytes | None) -> bytes:
    """Compile a ``ParsedCard`` and optional avatar into a self-contained MARE ``.avif``."""
    mc = _require_mare_core()
    v2_doc = card_to_v2_dict(card)
    imported = mc.import_tavern_json(json.dumps(v2_doc))
    mare_card: dict[str, Any] = imported["card"]
    _apply_tbm_attributes(mare_card, card)
    core = {
        k: v
        for k, v in mare_card.items()
        if k not in {"profile", "cast", "scene", "dialogue_examples", "prompt", "lore", "$schema"}
    }
    avif_avatar = _encode_avatar_avif(avatar_bytes)

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "card.yaml").write_text(json.dumps(core), encoding="utf-8")
        if "profile" in mare_card:
            (root / "profile.yaml").write_text(json.dumps(mare_card["profile"]), encoding="utf-8")
        if "scene" in mare_card:
            (root / "scene.yaml").write_text(json.dumps(mare_card["scene"]), encoding="utf-8")
        if mare_card.get("dialogue_examples"):
            (root / "dialogue.yaml").write_text(
                json.dumps(mare_card["dialogue_examples"]), encoding="utf-8"
            )
        if "prompt" in mare_card:
            (root / "prompt.yaml").write_text(json.dumps(mare_card["prompt"]), encoding="utf-8")
        if "lore" in mare_card:
            (root / "lore.yaml").write_text(json.dumps(mare_card["lore"]), encoding="utf-8")
        (root / "avatar.avif").write_bytes(avif_avatar)
        return bytes(mc.compile_dir(str(root)))
