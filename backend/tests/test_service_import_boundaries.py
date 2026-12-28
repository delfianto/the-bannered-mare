"""Architectural guard (BE-H2 / BE-09): slices must not reach into foreign repositories.

Every application module under ``src/<slice>/`` (regardless of filename — not only
``service.py``) must never import another slice's ``repository`` or
``repository_async``. Cross-slice READS go through a structural ``ReadPort``;
cross-slice WRITES go through the target slice's published service.

Only composition roots (``dependencies.py``), startup seeding (``fixtures``), and
the documented shared chat aggregate (``chat_message`` -> ``chat_session``) are
exempt.
"""

from __future__ import annotations

import ast
from pathlib import Path

_SRC = Path(__file__).resolve().parent.parent / "src"
_DATA_LAYER = {"repository", "repository_async"}
# Composition roots and data-layer files themselves are excluded; every other
# module (service.py, auxiliary.py, retrieval_service.py, router.py, etc.) is checked.
_EXEMPT_FILENAMES = {"__init__.py", "dependencies.py", "repository.py", "repository_async.py"}

_ALLOWED_PAIRS = {
    # Shared chat aggregate: chat_message and chat_session share one lifecycle for
    # generation claims, transcript_revision serialization, preview updates, and
    # eager-loaded async reads on the hot path.
    ("chat_message", "chat_session"),
}

_ALLOWED_IMPORTERS = {
    # Startup seeding runs outside the request/DI lifecycle and populates every slice.
    "fixtures",
}


def _imported_data_layer_slices(source: str, filename: str = "<string>") -> set[str]:
    """Slices whose repository/repository_async ``source`` imports (any import form)."""
    tree = ast.parse(source, filename=filename)
    imported: set[str] = set()

    def record(dotted: str) -> None:
        parts = dotted.split(".")
        if len(parts) >= 3 and parts[0] == "src" and parts[2] in _DATA_LAYER:
            imported.add(parts[1])

    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            record(node.module)
            if node.module.startswith("src."):
                for alias in node.names:
                    record(f"{node.module}.{alias.name}")
        elif isinstance(node, ast.Import):
            for alias in node.names:
                record(alias.name)
    return imported


def _find_violations(entries: list[tuple[str, str, str]]) -> list[str]:
    """Evaluate ``(importer_slice, filename, source)`` entries against boundary rules."""
    offenders: list[str] = []
    for importer, filename, source in entries:
        if filename in _EXEMPT_FILENAMES or importer in _ALLOWED_IMPORTERS:
            continue
        for imported in sorted(_imported_data_layer_slices(source, filename)):
            if imported == importer or (importer, imported) in _ALLOWED_PAIRS:
                continue
            offenders.append(f"{importer}/{filename} imports {imported}'s repository")
    return offenders


def test_no_application_module_imports_foreign_repository() -> None:
    entries: list[tuple[str, str, str]] = []
    for py_file in sorted(_SRC.rglob("*.py")):
        rel = py_file.relative_to(_SRC)
        if len(rel.parts) < 2:
            continue
        entries.append((rel.parts[0], "/".join(rel.parts[1:]), py_file.read_text()))

    offenders = _find_violations(entries)
    assert not offenders, (
        "An application module imports another slice's repository (BE-09). Route reads "
        "through a ReadPort and writes through the target slice's published service:\n  "
        + "\n  ".join(offenders)
    )


def test_guard_catches_ordinary_and_extracted_modules_and_allows_exemptions() -> None:
    synthetic = [
        ("persona", "service.py", "from src.character.repository import CharacterRepository\n"),
        (
            "chat_message",
            "auxiliary.py",
            "from src.rag.repository_async import AsyncEmbeddingRepository\n",
        ),
        (
            "rag",
            "retrieval_service.py",
            "import src.lore.repository\n",
        ),
        # Approved exemptions:
        (
            "chat_message",
            "generation.py",
            "from src.chat_session.repository_async import AsyncChatRepository\n",
        ),
        (
            "chat_message",
            "dependencies.py",
            "from src.rag.repository_async import AsyncEmbeddingRepository\n",
        ),
        ("fixtures", "seed_models.py", "from src.provider.repository import ProviderRepository\n"),
        # Same-slice repository import:
        (
            "rag",
            "retrieval_service.py",
            "from src.rag.repository_async import AsyncEmbeddingRepository\n",
        ),
    ]
    assert _find_violations(synthetic) == [
        "persona/service.py imports character's repository",
        "chat_message/auxiliary.py imports rag's repository",
        "rag/retrieval_service.py imports lore's repository",
    ]
