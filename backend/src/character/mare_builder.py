"""Helpers for safe raw MARE folder staging, building, and artifact packaging."""

from __future__ import annotations

import io
import json
import re
import tempfile
import uuid
import zipfile
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any, Literal

from PIL import Image

from src.core.exceptions import ValidationError

MareBuildFormat = Literal["avif", "zip", "yaml", "json"]

_SPLIT_PART_FILES: tuple[tuple[str, str], ...] = (
    ("profile", "profile.yaml"),
    ("cast", "cast.yaml"),
    ("scene", "scene.yaml"),
    ("dialogue_examples", "dialogue.yaml"),
    ("prompt", "prompt.yaml"),
    ("lore", "lore.yaml"),
)
_SCHEMA_URI = (
    "https://raw.githubusercontent.com/delfianto/mare-toolkit/main/spec/schema/1.0/"
    "character.schema.json"
)
_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _safe_rel_path(raw_name: str) -> PurePosixPath:
    normalized = raw_name.replace("\\", "/").lstrip("/")
    pure = PurePosixPath(normalized)
    if not pure.parts or any(part in {"", ".", ".."} for part in pure.parts):
        raise ValidationError(f"Unsafe path in uploaded folder: {raw_name!r}")
    return pure


def _strip_common_root(entries: list[tuple[PurePosixPath, bytes]]) -> list[tuple[Path, bytes]]:
    if not entries:
        raise ValidationError("Uploaded folder contains no files.")
    first_parts = {p.parts[0] for p, _ in entries}
    strip_root = len(first_parts) == 1 and all(len(p.parts) > 1 for p, _ in entries)
    result: list[tuple[Path, bytes]] = []
    for pure, data in entries:
        parts = pure.parts[1:] if strip_root else pure.parts
        result.append((Path(*parts), data))
    return result


def stage_uploaded_files(files: Sequence[tuple[str, bytes]], dest_dir: Path) -> Path:
    """Write uploaded ``(relative_name, bytes)`` pairs into ``dest_dir`` safely."""
    entries = [
        (_safe_rel_path(name), data) for name, data in files if name and not name.endswith("/")
    ]
    for rel, data in _strip_common_root(entries):
        target = dest_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    if not (dest_dir / "card.yaml").is_file():
        raise ValidationError("Raw MARE folder must contain 'card.yaml' at its root.")
    return dest_dir


def stage_zip_folder(zip_bytes: bytes, dest_dir: Path) -> Path:
    """Safely extract a raw MARE folder ``.zip`` into ``dest_dir``."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as exc:
        raise ValidationError("Uploaded .zip is not a valid ZIP archive.") from exc

    entries: list[tuple[PurePosixPath, bytes]] = []
    with archive:
        for info in archive.infolist():
            if info.is_dir() or info.filename.startswith("__MACOSX/"):
                continue
            entries.append((_safe_rel_path(info.filename), archive.read(info)))
    for rel, data in _strip_common_root(entries):
        target = dest_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    if not (dest_dir / "card.yaml").is_file():
        raise ValidationError("ZIP archive must contain a raw MARE folder with 'card.yaml'.")
    return dest_dir


def _slugify(name: str) -> str:
    slug = _SLUG_RE.sub("-", name.lower()).strip("-")
    return slug or "mare-card"


def _encode_image_avif(raw: bytes | None, *, fallback: bool = False) -> bytes | None:
    if raw is None:
        if not fallback:
            return None
        buf = io.BytesIO()
        Image.new("RGB", (64, 64), (36, 39, 58)).save(buf, format="AVIF")
        return buf.getvalue()
    if len(raw) >= 12 and raw[4:8] == b"ftyp" and b"avif" in raw[:24]:
        return raw
    image = Image.open(io.BytesIO(raw))
    image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
    buf = io.BytesIO()
    image.save(buf, format="AVIF")
    return buf.getvalue()


def _build_identity(payload: dict[str, Any]) -> dict[str, Any]:
    display_name = str(payload.get("display_name") or "").strip()
    if not display_name:
        raise ValidationError("display_name is required to build a MARE card.")
    token = str(payload.get("reference_token") or "").strip() or display_name.split()[0]
    identity: dict[str, Any] = {
        "display_name": display_name,
        "reference_token": token,
    }
    aliases = [str(a).strip() for a in (payload.get("aliases") or []) if str(a).strip()]
    if aliases:
        identity["aliases"] = aliases
    pronouns = payload.get("pronouns")
    if isinstance(pronouns, dict) and pronouns.get("subject"):
        identity["pronouns"] = {k: v for k, v in pronouns.items() if v}
    return identity


def _build_attributes(payload: dict[str, Any]) -> dict[str, Any] | None:
    attrs: dict[str, Any] = {}
    species = str(payload.get("species") or "").strip()
    if species:
        attrs["species"] = {"value": species}
    gender = str(payload.get("gender") or "").strip().lower()
    custom_gender = str(payload.get("custom_gender") or "").strip()
    if gender in {"male", "female", "non-binary"}:
        attrs["gender"] = {"value": gender}
    elif gender or custom_gender:
        attrs["gender"] = {"value": "other", "custom": custom_gender or gender}
    age_raw = str(payload.get("age") or "").strip()
    if age_raw:
        attrs["age"] = {"value": int(age_raw)} if age_raw.isdigit() else {"descriptor": age_raw}
    return attrs or None


def _build_profile(payload: dict[str, Any]) -> dict[str, Any]:
    profile: dict[str, Any] = {
        "description": str(payload.get("description") or "").strip(),
    }
    for key in ("tagline", "backstory", "personality_text"):
        val = str(payload.get(key) or "").strip()
        if val:
            profile[key] = val
    traits = [
        {"trait": str(t["trait"]).strip(), "detail": str(t.get("detail") or "").strip()}
        for t in (payload.get("personality") or [])
        if isinstance(t, dict) and str(t.get("trait") or "").strip()
    ]
    if traits:
        profile["personality"] = traits
    for key in ("likes", "dislikes", "goals", "fears", "flaws", "quirks", "abilities"):
        items = [str(v).strip() for v in (payload.get(key) or []) if str(v).strip()]
        if items:
            profile[key] = items
    rules = [
        r for r in (payload.get("behavior_rules") or []) if isinstance(r, dict) and r.get("rule")
    ]
    if rules:
        profile["behavior_rules"] = rules
    return profile


def _build_scene(payload: dict[str, Any]) -> dict[str, Any] | None:
    scenario = str(payload.get("scenario") or "").strip()
    raw_greetings = payload.get("greetings") or []
    greetings: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_greetings):
        if isinstance(item, str) and item.strip():
            greetings.append(
                {
                    "id": f"g{idx + 1}",
                    "label": "Default" if idx == 0 else f"Alternate {idx}",
                    "content": item.strip(),
                }
            )
        elif isinstance(item, dict) and str(item.get("content") or "").strip():
            greetings.append(
                {
                    "id": str(item.get("id") or f"g{idx + 1}"),
                    "label": str(
                        item.get("label") or ("Default" if idx == 0 else f"Alternate {idx}")
                    ),
                    "content": str(item["content"]).strip(),
                }
            )
    if not scenario and not greetings:
        return None
    scene: dict[str, Any] = {}
    if scenario:
        scene["scenario"] = scenario
    if greetings:
        scene["greetings"] = greetings
        scene["default_greeting"] = greetings[0]["id"]
    return scene


def _build_prompt(payload: dict[str, Any]) -> dict[str, Any] | None:
    system = str(payload.get("system_prompt") or "").strip()
    post_history = str(payload.get("post_history") or "").strip()
    dp_text = str(payload.get("depth_prompt_text") or "").strip()
    if not (system or post_history or dp_text):
        return None
    prompt: dict[str, Any] = {"template_dialect": "mare-tmpl@1"}
    if system:
        prompt["system"] = system
    if post_history:
        prompt["post_history"] = post_history
    if dp_text:
        prompt["depth_prompt"] = {
            "text": dp_text,
            "depth": int(payload.get("depth_prompt_depth") or 4),
            "role": str(payload.get("depth_prompt_role") or "system"),
        }
    return prompt


def _build_optional_sections(card: dict[str, Any], payload: dict[str, Any]) -> None:
    if voice_style := str(payload.get("voice_style") or "").strip():
        card["voice"] = {"style": voice_style}
    if dialogue := payload.get("dialogue_examples"):
        card["dialogue_examples"] = dialogue
    if cast := payload.get("cast"):
        card["cast"] = cast
    if lore_entries := payload.get("lore_entries"):
        card["lore"] = {"entries": lore_entries}
    tags = [_slugify(str(t)) for t in (payload.get("tags") or []) if str(t).strip()]
    if tags:
        card["taxonomy"] = {"tags": list(dict.fromkeys(tags))}
    if rating := str(payload.get("content_rating") or "").strip():
        card["content_rating"] = {"rating": rating}


def build_mare_card_dict(payload: dict[str, Any]) -> dict[str, Any]:
    """Build a MARE 1.0 card dict from structured builder form data."""
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    card: dict[str, Any] = {
        "$schema": _SCHEMA_URI,
        "spec": "mare",
        "spec_version": "1.0.0",
        "id": str(uuid.uuid4()),
        "actor_kind": str(payload.get("actor_kind") or "character"),
        "revision": 1,
        "created_at": now,
        "updated_at": now,
        "identity": _build_identity(payload),
        "profile": _build_profile(payload),
        "provenance": {
            "creator": {"name": str(payload.get("creator") or "unknown").strip() or "unknown"},
            "license": str(payload.get("license") or "LicenseRef-private").strip(),
            "authoring_tool": "the-bannered-mare web builder",
        },
    }
    if version := str(payload.get("version") or "").strip():
        card["provenance"]["version"] = version
    if notes := str(payload.get("notes") or "").strip():
        card["provenance"]["notes"] = notes
    if attrs := _build_attributes(payload):
        card["attributes"] = attrs
    if scene := _build_scene(payload):
        card["scene"] = scene
    if prompt := _build_prompt(payload):
        card["prompt"] = prompt
    _build_optional_sections(card, payload)
    return card


def _write_split_yaml_dir(root: Path, card: dict[str, Any], mc: Any) -> None:
    split_keys = {k for k, _ in _SPLIT_PART_FILES}
    core = {k: v for k, v in card.items() if k not in split_keys and k != "$schema"}
    (root / "card.yaml").write_text(mc.format_card_yaml(json.dumps(core)), encoding="utf-8")
    for field, file_name in _SPLIT_PART_FILES:
        val = card.get(field)
        if val:
            (root / file_name).write_text(mc.format_card_yaml(json.dumps(val)), encoding="utf-8")


def _zip_directory(root: Path, top_folder: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(root.rglob("*")):
            if file_path.is_file():
                zf.write(
                    file_path, arcname=f"{top_folder}/{file_path.relative_to(root).as_posix()}"
                )
    return buf.getvalue()


def build_mare_artifact(
    payload: dict[str, Any],
    mc: Any,
    *,
    output_format: MareBuildFormat = "avif",
    avatar_bytes: bytes | None = None,
    extra_images: Sequence[bytes] = (),
    signing_key: str | None = None,
    slim: bool = False,
    allow_errors: bool = False,
) -> tuple[bytes, str, str]:
    """Build a MARE 1.0 artifact (`.avif`, `.zip`, `.mare.yaml`, or `.mare.json`).

    Returns ``(content_bytes, media_type, filename)``.
    """
    card = build_mare_card_dict(payload)
    slug = _slugify(card["identity"]["display_name"])

    if output_format == "json":
        return (
            json.dumps(card, indent=2, ensure_ascii=False).encode("utf-8"),
            "application/json",
            f"{slug}.mare.json",
        )
    if output_format == "yaml":
        yaml_text = str(mc.format_card_yaml(json.dumps(card)))
        return yaml_text.encode("utf-8"), "application/yaml", f"{slug}.mare.yaml"

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _write_split_yaml_dir(root, card, mc)
        avatar_avif = _encode_image_avif(avatar_bytes, fallback=output_format == "avif")
        if avatar_avif is not None:
            (root / "avatar.avif").write_bytes(avatar_avif)
        for idx, raw_img in enumerate(extra_images, start=1):
            encoded = _encode_image_avif(raw_img)
            if encoded is not None:
                (root / f"{idx:02d}.avif").write_bytes(encoded)
        if output_format == "zip":
            return _zip_directory(root, slug), "application/zip", f"{slug}.zip"
        compiled = bytes(
            mc.compile_dir(
                str(root),
                key=signing_key,
                slim=slim,
                allow_errors=allow_errors,
            )
        )
        return compiled, "image/avif", f"{slug}.avif"
