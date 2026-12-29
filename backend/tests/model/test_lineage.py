"""Tests for provider-identifier slug normalization."""

from src.model.lineage import normalize_slug


class TestNormalizeSlug:
    def test_strips_vendor_prefix(self) -> None:
        assert normalize_slug("deepseek/deepseek-v4-pro") == "deepseek-v4-pro"

    def test_strips_variant_suffix(self) -> None:
        assert normalize_slug("llama-3.3-70b:free") == "llama-3.3-70b"

    def test_strips_both_and_lowercases(self) -> None:
        assert normalize_slug("Meta/Llama-3.3-70B:free") == "llama-3.3-70b"

    def test_bare_identifier_is_unchanged_but_lowered(self) -> None:
        assert normalize_slug("GPT-4o") == "gpt-4o"
