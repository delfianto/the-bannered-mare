"""Canonical name recovery and attribute enrichment for parsed character cards."""

import re

from src.character.card_types import ParsedCard

# --- Canonical name recovery --------------------------------------------------
# The card `name` field does double duty: it's both the storefront listing title AND
# the {{char}} prompt token. So creators routinely stuff it with SEO junk ("Mina — Your
# Mean and Bratty Stepsister Catches you Sleeping in her Bed") or a bare role ("Shy
# Cousin") while the character's actual name hides in a "Name:" line in the description.
# We only touch a `name` that isn't already a usable personal name, and only replace it
# with a validated, name-shaped candidate -- otherwise the original is kept (a genuinely
# anonymous role like "Your Young Homeroom Teacher" has no name to recover, and leaving
# it is correct). `name` is never blanked.

# Role / relationship / descriptor tokens that disqualify a string from reading as a
# clean personal name. Lowercase connectors ("the", "and") already fail the capitalized-
# word test below; this set is what catches the Capitalized title words a name never has
# ("Cousin", "Teacher", "Young", "Stepsister").
_NON_NAME_TOKENS = frozenset(
    {
        "your", "my", "the", "a", "an", "this", "that",
        # relationships / roles
        "teacher", "professor", "cousin", "sister", "stepsister", "brother", "stepbrother",
        "mother", "mom", "mommy", "father", "dad", "daddy", "stepmom", "stepmother",
        "stepdad", "stepfather", "roommate", "bestfriend", "friend", "boss", "stranger",
        "neighbor", "girlfriend", "boyfriend", "wife", "husband", "aunt", "auntie", "uncle",
        "niece", "nephew", "maid", "nurse", "senpai", "master", "mistress", "landlord",
        "landlady", "babysitter", "king", "queen", "prince", "princess", "doctor",
        "secretary", "assistant", "waifu",
        # generic person nouns
        "girl", "boy", "guy", "man", "woman", "lady", "gal", "guys", "girls",
        # common title adjectives / hooks
        "mean", "bratty", "shy", "young", "old", "cute", "hot", "sexy", "horny", "naughty",
        "new", "best", "homeroom", "dominant", "submissive", "innocent", "lonely",
        # scenario verbs that leak into marketplace titles
        "catches", "catch", "sleeping", "sleeps", "meets", "wants", "needs",
    }
)  # fmt: skip

# Separators a creator uses to bolt a title onto a real name: em/en dash, spaced hyphen,
# colon, pipe, slash, comma. A bare hyphen with NO surrounding spaces is preserved so
# compound names ("Daro-Soraya") survive intact.
_NAME_TITLE_SEPARATOR = re.compile(r"\s*(?:[—–|/:,]|(?<=\s)-(?=\s))\s*")

# A "<qualifier> name:" / "name(...)" label. The qualifier is captured so we can tell the
# character's own name from {{user}}'s or a mere handle, and stitch a split first + last
# label back together. Matches the PList/W++ ``name(...)`` form too, e.g.
# ``[{{char}} name(Mina Eun-Hee);``.
_NAME_LABEL_PATTERN = re.compile(
    r"\b(?P<qual>first|given|last|family|sur|real|full|char(?:acter)?"
    r"|nick|user|player|your|my|pen|code|screen|display)?"
    r"\s*name\b\s*[:(]\s*\**\s*(?P<val>[^\n;)*.]{2,40})",
    re.IGNORECASE,
)
# Qualifiers that scope the label to someone/something other than the character's real
# name -- {{user}}, or a handle rather than a birth name -- so the match is ignored.
_NAME_LABEL_SKIP = frozenset(
    {"your", "my", "user", "player", "nick", "pen", "code", "screen", "display"}
)
_NAME_LABEL_GIVEN = frozenset({"first", "given"})
_NAME_LABEL_FAMILY = frozenset({"last", "family", "sur"})

# A descriptive clause trailing a name in a label value: a connector word ("Elara the
# Shy Cousin", "Dan aka the Boss") or a separator ("Elara, the cousin" / "Elara — Shy
# Cousin"). Trimming it salvages the leading name. Deliberately narrow: it only fires on
# an explicit connector/separator, so a bare "Big Sister Yuki" (name last, no connector)
# is left alone rather than yielding a wrong "Big".
_NAME_TRAILING_CLAUSE = re.compile(
    r"(?:\s+(?:the|an?|of|aka|a\.k\.a\.?|from|who|that)\b|\s*[—–,:/|]).*$",
    re.IGNORECASE,
)


def _clean_person_name(text: str) -> str:
    """Return ``text`` if it reads as a personal name -- 1-4 capitalized, name-shaped
    words with no role/title token -- else "". This is both the gate that protects an
    already-clean ``name`` and the validator every recovered candidate must pass.
    """
    candidate = text.strip(" \t.,;:!?-—–/|\"'")
    words = candidate.split()
    if not (1 <= len(words) <= 4) or len(candidate) > 40:
        return ""
    if any(w.lower() in _NON_NAME_TOKENS for w in words):
        return ""
    if not all(re.fullmatch(r"[A-Z][A-Za-z'’.-]*", w) for w in words):
        return ""
    return candidate


def _salvage_leading_name(raw: str) -> str:
    """Recover the leading name from a label value carrying a trailing descriptive clause
    ("Elara the Shy Cousin" -> "Elara"). Returns "" when there's no such clause to trim,
    so it only ever kicks in after ``_clean_person_name`` has already rejected the value.
    """
    trimmed = _NAME_TRAILING_CLAUSE.sub("", raw).strip()
    return _clean_person_name(trimmed) if trimmed != raw.strip() else ""


def _name_from_title(name: str) -> str:
    """Take the segment before the first title separator, if that segment is a clean
    name ("Mina — Your Mean...Stepsister" -> "Mina"). Returns "" when there's no
    separator or the leading segment is itself a role ("Bestfriend / roommate").
    """
    first = _NAME_TITLE_SEPARATOR.split(name, maxsplit=1)[0]
    return _clean_person_name(first) if first != name else ""


def _extract_label_candidate(raw: str) -> str:
    return _clean_person_name(raw) or _salvage_leading_name(raw)


def _assemble_labeled_names(
    scored: list[tuple[int, int, str]], given: str, family: str
) -> list[str]:
    """Combine split given/family halves and return unique names, fullest first."""
    if given and family and (combined := _clean_person_name(f"{given} {family}")):
        scored.append((len(combined.split()), 0, combined))
    for part in (given, family):  # a lone half still beats nothing
        if part:
            scored.append((len(part.split()), 0, part))
    scored.sort(reverse=True)
    # De-dup preserving the fullest-first order.
    return list(dict.fromkeys(name for _, _, name in scored))


def _labeled_name_candidates(text: str) -> list[str]:
    """Every name-shaped candidate from explicit labels in the prose, fullest first.

    We want the *fullest* name a card offers, so we don't stop at the first ``Name:`` --
    we gather them all. A separate given + family label ("First Name: Kalina" / "Last
    Name: Potocka") is stitched into one full name; labels scoped to {{user}} or to a
    handle ("Your name:", "Nickname:") are dropped; results are ordered by word count so
    the most complete spelling wins, ties broken by order of appearance.
    """
    given = family = ""
    scored: list[tuple[int, int, str]] = []  # (word_count, -position, name); higher wins
    for order, m in enumerate(_NAME_LABEL_PATTERN.finditer(text)):
        qual = (m.group("qual") or "").lower()
        if qual in _NAME_LABEL_SKIP:
            continue
        value = _extract_label_candidate(m.group("val"))
        if not value:
            continue
        if qual in _NAME_LABEL_GIVEN:
            given = given or value
        elif qual in _NAME_LABEL_FAMILY:
            family = family or value
        else:
            scored.append((len(value.split()), -order, value))
    return _assemble_labeled_names(scored, given, family)


def _name_extends(current: str, fuller: str) -> bool:
    """True if ``fuller`` is the same name spelled out longer -- every word of the current
    name reappears in it and it adds at least one more ("Mina" -> "Mina Eun-Hee"). Guards
    the upgrade of an already-clean name so it can only ever grow into its own fuller form,
    never flip to an unrelated name that merely appears elsewhere in the prose.
    """
    cur = current.lower().split()
    ful = fuller.lower().split()
    return len(ful) > len(cur) and set(cur).issubset(set(ful))


def fill_canonical_name(card: ParsedCard) -> ParsedCard:
    """Set ``name`` to the character's actual, fullest name when we can recover one.

    - A ``name`` that already reads as a personal name is upgraded to the fullest labeled
      name that clearly extends it ("Mina" -> "Mina Eun-Hee"), and otherwise left untouched.
    - A role/title ``name`` is replaced by the fullest 'Name:' label in the prose (highest
      confidence), else by splitting a title off the ``name`` field.
    - If nothing name-shaped is found, the original stays -- ``name`` is never blanked.
    """
    haystack = "\n".join(filter(None, [card.description, card.personality]))
    candidates = _labeled_name_candidates(haystack)
    current = _clean_person_name(card.name)
    if current:
        # Only grow into our own fuller form; among those, take the fullest.
        for candidate in candidates:
            if _name_extends(current, candidate):
                card.name = candidate
                break
        return card
    if candidates:
        card.name = candidates[0]
    elif title := _name_from_title(card.name):
        card.name = title
    return card


# Most cards leave species/gender/age unset (the bannered_mare extension is our
# own invention -- essentially nobody in the wider card ecosystem uses it) but
# often bake them into description/personality as an informal "character sheet":
# "**Age:** 19", "🎂 Age: 20", "{{char}} sex(Female)". Anchored to an explicit
# label immediately followed by `:` or `(` -- deliberately does NOT try to infer
# from unlabeled prose ("a mesmerizing Khajiit dancer"), since a wrong guess
# writes bad data into a filterable field, which is worse than leaving it blank.
_ATTR_LABEL_PATTERNS = {
    "age": re.compile(r"\bage\b\s*[:(]\s*\**\s*([^\n;)*]{1,20})", re.IGNORECASE),
    "gender": re.compile(r"\b(?:sex|gender)\b\s*[:(]\s*\**\s*([^\n;)*]{1,20})", re.IGNORECASE),
    # "ethnicity"/"nationality" are deliberately NOT species synonyms. There is no
    # ethnicity column on Character (core/persistence/models/character.py), and
    # real-world human cards routinely carry "Ethnicity: American" / "Nationality:
    # Korean" -- feeding those in only lands a nationality in `species`, which is
    # worse than leaving it blank. Only "race"/"species" (the fantasy/TTRPG sense)
    # map here; an occasional "Ethnicity: Elvish" is the rare miss we accept to
    # avoid corrupting the common human case.
    "species": re.compile(r"\b(?:race|species)\b\s*[:(]\s*\**\s*([^\n;)*]{1,30})", re.IGNORECASE),
}


def _extract_labeled_attribute(text: str, pattern: re.Pattern[str]) -> str:
    match = pattern.search(text)
    return match.group(1).strip(" .,;*") if match else ""


def fill_baked_in_attributes(card: ParsedCard) -> ParsedCard:
    """Fill species/gender/age from an explicit label in description/personality,
    but only where the card's own (higher-confidence) extension fields left them
    blank -- extension data always wins over text extraction.
    """
    haystack = "\n".join(filter(None, [card.description, card.personality]))
    if not haystack:
        return card
    if not card.age:
        card.age = _extract_labeled_attribute(haystack, _ATTR_LABEL_PATTERNS["age"])
    if not card.gender and not card.custom_gender:
        card.gender = _extract_labeled_attribute(haystack, _ATTR_LABEL_PATTERNS["gender"])
    if not card.species:
        card.species = _extract_labeled_attribute(haystack, _ATTR_LABEL_PATTERNS["species"])
    return card


# ---------------------------------------------------------------------------
# Prose-inferred fallback (lower confidence than a labeled field)
#
# Many cards never put species/age/gender in a `label:` field -- they state them
# in ordinary prose ("a mesmerizing Khajiit dancer", "a 24 year old woman", or
# just consistent she/her). These heuristics recover that, but ONLY for fields
# still blank after the extension + labeled-field passes, so a labeled value can
# never be overridden by a weaker prose guess. Kept deliberately conservative:
# leaving a field blank beats writing a wrong value into a filterable column.
# ---------------------------------------------------------------------------

# "24 year old", "24-year-old", "24yo", "aged 24". The number is captured from
# whichever alternative matched.
_AGE_PROSE_PATTERN = re.compile(
    r"\b(\d{1,3})[\s-]*(?:years?|yrs?)[\s-]*old\b"
    r"|\b(\d{1,3})\s*y[/.]?\s*o\b"
    r"|\baged\s+(\d{1,3})\b",
    re.IGNORECASE,
)

# Gendered pronouns/nouns that describe the character. Third-person cards state
# gender through these far more often than through a label. Pronouns dominate the
# signal; nouns disambiguate. {{user}} pronouns leak in (a female char with a
# male {{user}} still reads majority-female), so the tally requires a clear
# majority rather than a bare lead -- see _infer_gender_from_prose.
_FEMALE_TOKENS = re.compile(
    r"\b(?:she|her|hers|herself|woman|women|girl|girls|lady|ladies|gal|female|"
    r"mom|mother|sister|stepsister|daughter|aunt|niece|girlfriend|wife|widow|"
    r"queen|princess|goddess|actress|waitress)\b",
    re.IGNORECASE,
)
_MALE_TOKENS = re.compile(
    r"\b(?:he|him|his|himself|man|men|boy|boys|guy|guys|gentleman|male|"
    r"dad|father|brother|stepbrother|son|uncle|nephew|boyfriend|husband|widower|"
    r"king|prince|actor|waiter)\b",
    re.IGNORECASE,
)

# Curated race/species vocabulary for the prose fallback. Distinctive fantasy /
# supernatural / sci-fi races that are rarely metaphors; each maps its spelling
# variants to a canonical form. Figurative/complimentary words common in RP prose
# -- "angel", "demon", "goddess", "devil", "monster", "beast", "siren" -- are
# intentionally EXCLUDED so a human character described as "an angel" isn't stamped
# with a species. Extend as real cards require.
_SPECIES_VOCAB: dict[str, list[str]] = {
    "Human": ["humans?"],
    "Elf": ["elf", "elves", "elven", "elvish"],
    "Dwarf": ["dwarf", "dwarves", "dwarven"],
    "Orc": ["orc", "orcs", "orcish", "orsimer"],
    "Halfling": ["halfling", "halflings"],
    "Gnome": ["gnome", "gnomes"],
    "Tiefling": ["tiefling", "tieflings"],
    "Dragonborn": ["dragonborn"],
    "Drow": ["drow"],
    "Khajiit": ["khajiit"],
    "Argonian": ["argonian", "argonians"],
    "Nord": ["nord", "nords"],
    "Breton": ["breton", "bretons"],
    "Redguard": ["redguard", "redguards"],
    "Altmer": ["altmer", "high elf"],
    "Dunmer": ["dunmer", "dark elf"],
    "Bosmer": ["bosmer", "wood elf"],
    "Vampire": ["vampire", "vampires", "vampiric"],
    "Werewolf": ["werewolf", "werewolves", "lycan", "lycanthrope"],
    "Succubus": ["succubus", "succubi"],
    "Incubus": ["incubus", "incubi"],
    "Kitsune": ["kitsune"],
    "Neko": ["neko", "catgirl", "cat-girl", "nekomimi"],
    "Naga": ["naga"],
    "Lamia": ["lamia"],
    "Harpy": ["harpy", "harpies"],
    "Centaur": ["centaur", "centaurs"],
    "Mermaid": ["mermaid", "merfolk", "merman", "mermaid"],
    "Android": ["android", "androids"],
    "Cyborg": ["cyborg", "cyborgs"],
    "Robot": ["robot", "robots", "robotic"],
    "Elemental": ["elemental"],
}
_SPECIES_PROSE_PATTERNS = [
    (canonical, re.compile(r"\b(?:" + "|".join(variants) + r")\b", re.IGNORECASE))
    for canonical, variants in _SPECIES_VOCAB.items()
]


def _infer_age_from_prose(text: str) -> str:
    match = _AGE_PROSE_PATTERN.search(text)
    if not match:
        return ""
    return next(g for g in match.groups() if g)


def _infer_gender_from_prose(text: str) -> str:
    female = len(_FEMALE_TOKENS.findall(text))
    male = len(_MALE_TOKENS.findall(text))
    total = female + male
    if total < 2:  # too little signal to call
        return ""
    if female > male and female / total >= 0.6:
        return "Female"
    if male > female and male / total >= 0.6:
        return "Male"
    return ""


def _infer_species_from_prose(text: str) -> str:
    """Return the canonical species whose vocabulary term appears earliest in the
    text (a card names one species; earliest-wins keeps it deterministic)."""
    best_pos: int | None = None
    best_canonical = ""
    for canonical, pattern in _SPECIES_PROSE_PATTERNS:
        match = pattern.search(text)
        if match and (best_pos is None or match.start() < best_pos):
            best_pos = match.start()
            best_canonical = canonical
    return best_canonical


def fill_prose_inferred_attributes(card: ParsedCard) -> ParsedCard:
    """Second pass: infer species/age/gender from unlabeled prose, filling only
    fields still blank after ``fill_baked_in_attributes``. Never overrides a
    labeled or extension value -- prose is the lowest-confidence source.
    """
    haystack = "\n".join(filter(None, [card.description, card.personality]))
    if not haystack:
        return card
    if not card.age:
        card.age = _infer_age_from_prose(haystack)
    if not card.gender and not card.custom_gender:
        card.gender = _infer_gender_from_prose(haystack)
    if not card.species:
        card.species = _infer_species_from_prose(haystack)
    return card
