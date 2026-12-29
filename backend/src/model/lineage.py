"""Best-effort mapping of a raw provider identifier to a family and a canonical slug.

Provider identifiers are spelled differently per provider (`deepseek/deepseek-v4-pro`
on OpenRouter, bare `deepseek-v4-pro` on OpenCode). These helpers derive a
provider-independent slug and guess the owning family for models discovered at
runtime. Seed data declares family + slug explicitly, so this is only a fallback
for auto-created (persisted-from-discovery) models — the user can correct afterward.
"""

from sqlalchemy.orm import Session

from src.model_family.models import ModelFamily

# Ordered most-specific first; the first rule whose every keyword appears in the
# lowercased identifier wins and resolves to the first family whose lowercased
# name contains the rule's substring.
_FAMILY_MATCH_RULES: list[tuple[tuple[str, ...], str]] = [
    (("deepseek", "r1"), "r1"),
    (("deepseek", "v4"), "deepseek v4"),
    (("deepseek",), "deepseek"),
    (("glm-5",), "glm 5"),
    (("glm",), "glm"),
    (("minimax-m3",), "minimax m3"),
    (("minimax",), "minimax"),
    (("kimi",), "kimi"),
    (("mimo",), "mimo"),
    (("qwen",), "qwen"),
    (("gemma",), "gemma"),
    (("mistral",), "mistral"),
    (("llama",), "llama"),
]


def normalize_slug(model_identifier: str) -> str:
    """Provider-independent slug: drop any vendor prefix and variant suffix, lowercase.

    ``deepseek/deepseek-v4-pro`` -> ``deepseek-v4-pro``; ``llama-3.3-70b:free`` ->
    ``llama-3.3-70b``. Not guaranteed to unify proprietary delimiter differences
    (``claude-opus-4.8`` vs ``claude-opus-4-8``) — those rely on declared seed slugs.
    """
    tail = model_identifier.rsplit("/", 1)[-1]
    tail = tail.split(":", 1)[0]
    return tail.strip().lower()


def _matches_catalog_identifier(family: ModelFamily, normalized: str) -> bool:
    """True when ``normalized`` matches any identifier declared in ``family.extra_metadata``."""
    identifiers = (family.extra_metadata or {}).get("models", [])
    if not isinstance(identifiers, list):
        return False
    return any(
        normalize_slug(identifier).replace(".", "-") == normalized
        for identifier in identifiers
        if isinstance(identifier, str)
    )


def _match_family_by_keywords(families: list[ModelFamily], lower_id: str) -> ModelFamily | None:
    """Return the first family matching the highest-priority keyword rule."""
    for keywords, name_substring in _FAMILY_MATCH_RULES:
        if all(keyword in lower_id for keyword in keywords):
            for family in families:
                if name_substring in family.name.lower():
                    return family
    return None


def resolve_family(db: Session, model_identifier: str) -> ModelFamily | None:
    """Best-effort family for a raw identifier via catalog lookup, then keyword rules."""
    lower_id = model_identifier.lower()
    # Exact catalog identifiers take precedence over broad generation keywords.
    # Native Claude uses hyphens where aggregators use dots.
    normalized = normalize_slug(lower_id).replace(".", "-")
    families = db.query(ModelFamily).all()
    for family in families:
        if _matches_catalog_identifier(family, normalized):
            return family
    return _match_family_by_keywords(families, lower_id)
