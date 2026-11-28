import re

# Keywords indicating an organization, practice, clinic, or lab rather than an individual person
CLINIC_MARKERS: tuple[str, ...] = (
    "zahnarztpraxis",
    "praxisklinik",
    "praxis für",
    "praxis",
    "klinik",
    "dentallabor",
    "kieferorthopädie",
    "oralchirurgie",
    "zahnheilkunde",
    "zahngesundheit",
    "gesundheitszentrum",
    "zentrum",
    "partner",
    "kollegen",
    "dres.",
)

# Standalone generic profession labels that shouldn't be treated as clinic names
GENERIC_PROFESSIONS: tuple[str, ...] = (
    "zahnarzt",
    "zahnartzt",
    "zahnaerztin",
    "zahnärztin",
    "kieferorthopädie",
    "oralchirurgie",
    "dentist",
)

DOCTOR_TITLE_PATTERN = re.compile(
    r"(?:\b|^)(Prof\.\s*Dr\.|Dr\.\s*med\.\s*dent\.|Dr\.\s*Stom\.|Dres\.|Dr\.|Prof\.|Doctor|Dr)(?=\s|$|[,\-.])",
    re.IGNORECASE,
)


def _extract_name_tokens(text: str) -> set[str]:
    """Extract normalized lowercase name tokens, excluding titles."""
    cleaned = DOCTOR_TITLE_PATTERN.sub("", text).lower()
    return set(re.findall(r"\b[a-zäöüß]{2,}\b", cleaned))


def deduplicate_phrase(text: str) -> str:
    """Remove redundant name repetitions even when one instance has a title and one does not.

    Handles:
      - 'Robert Pollinger Dr. Robert Pollinger' -> 'Dr. Robert Pollinger'
      - 'Reichert Dr. Rainer Reichert' -> 'Dr. Rainer Reichert'
      - 'Grötsch Dr. Grötsch' -> 'Dr. Grötsch'
      - 'Thomas Maier Dr.Thomas Maier' -> 'Dr. Thomas Maier'
      - 'Zahnartzt Thomas Thyroff Thomas Thyroff' -> 'Thomas Thyroff'
    """
    cleaned = (text or "").strip()
    if not cleaned:
        return ""

    # Collapse multiple consecutive whitespace characters
    cleaned = re.sub(r"\s+", " ", cleaned)

    # Insert missing space in titles like 'Dr.Thomas' -> 'Dr. Thomas'
    cleaned = re.sub(r"(\bDr\.)([A-ZÄÖÜa-zäöü])", r"\1 \2", cleaned)

    # Strip standalone profession prefixes when followed by person name
    cleaned = re.sub(
        r"^(?:zahnarzt|zahnartzt|zahnaerztin|zahnärztin)\s+",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )

    # 1. Title-based deduplication: e.g. 'Robert Pollinger Dr. Robert Pollinger'
    m = DOCTOR_TITLE_PATTERN.search(cleaned)
    if m and m.start() > 1:
        before = cleaned[: m.start()].strip(" ,-")
        after = cleaned[m.start() :].strip()
        t_before = _extract_name_tokens(before)
        t_after = _extract_name_tokens(after)
        if t_before and t_before.issubset(t_after):
            cleaned = after

    # 2. Check if identical halves match (e.g. 'Thomas Thyroff Thomas Thyroff')
    words = cleaned.split()
    n = len(words)
    if n >= 2:
        half = n // 2
        w1 = [w.lower() for w in words[:half]]
        w2 = [w.lower() for w in words[half:]]
        if w1 == w2:
            cleaned = " ".join(words[:half])

    # 3. Match repeated adjacent word sequences of 2 or more words
    pattern = re.compile(r"\b(.{3,40}?)\s+\1\b", re.IGNORECASE)
    cleaned = pattern.sub(r"\1", cleaned).strip()

    return cleaned


def combine_column_values(values: list[str]) -> str:
    """Combine multiple column values avoiding duplicates or nested substrings.

    e.g. ['Robert Pollinger', 'Dr. Robert Pollinger'] -> 'Dr. Robert Pollinger'
    """
    unique: list[str] = []
    for val in values:
        v = (val or "").strip()
        if not v:
            continue
        v_tokens = _extract_name_tokens(v)
        # Skip if identical or all its tokens are already in an accumulated value
        is_redundant = False
        for u in unique:
            u_tokens = _extract_name_tokens(u)
            if v.lower() == u.lower() or (v_tokens and v_tokens.issubset(u_tokens)):
                is_redundant = True
                break
        if is_redundant:
            continue
        # Remove any earlier value whose tokens are a subset of the new more detailed value
        unique = [
            u
            for u in unique
            if not (_extract_name_tokens(u) and _extract_name_tokens(u).issubset(v_tokens))
        ]
        unique.append(v)
    return " ".join(unique)


def _split_clinic_and_person(name_str: str) -> tuple[str | None, str | None]:
    """Split mixed strings into (clinic_name, person_name)."""
    # 1. Delimiter-based split (-, |, /)
    for delim in (" - ", " | ", " / "):
        if delim in name_str:
            parts = [p.strip() for p in name_str.split(delim, 1)]
            p0_has_clinic = any(m in parts[0].lower() for m in CLINIC_MARKERS)
            p1_has_clinic = any(m in parts[1].lower() for m in CLINIC_MARKERS)
            if p0_has_clinic and not p1_has_clinic:
                return parts[0], parts[1]
            if p1_has_clinic and not p0_has_clinic:
                return parts[1], parts[0]

    # 2. Check if a doctor title separates the clinic from the doctor
    # e.g. 'Zahnarztpraxis am Kolbichtenhang Dr. Thorsten Passauer'
    title_match = DOCTOR_TITLE_PATTERN.search(name_str)
    if title_match and title_match.start() > 3:
        clinic_part = name_str[: title_match.start()].strip(" ,-.")
        person_part = name_str[title_match.start() :].strip()
        if any(m in clinic_part.lower() for m in CLINIC_MARKERS):
            return clinic_part, person_part

    # 3. Pure clinic without a doctor name
    if any(m in name_str.lower() for m in CLINIC_MARKERS) and not title_match:
        return name_str, None

    # 4. Pure person
    return None, name_str


def _split_person_name(person_str: str) -> tuple[str | None, str | None, str | None]:
    """Extract (title, first_name, last_name) from a person name."""
    cleaned = person_str.strip()
    title = None

    match = DOCTOR_TITLE_PATTERN.search(cleaned)
    if match:
        title = match.group(0).strip()
        cleaned = (cleaned[: match.start()] + cleaned[match.end() :]).strip(" ,-.")

    parts = cleaned.split()
    if not parts:
        return title, None, None
    if len(parts) == 1:
        return title, None, parts[0]
    return title, parts[0], " ".join(parts[1:])


def clean_lead(
    raw_first_name: str | None,
    raw_last_name: str | None,
    raw_company: str | None,
) -> dict:
    """Disentangle clinic names from doctor names, remove duplicates, and generate clean salutations."""
    first_name_str = deduplicate_phrase(raw_first_name or "")
    last_name_str = deduplicate_phrase(raw_last_name or "")
    company_str = deduplicate_phrase(raw_company or "")

    # Compare first_name and last_name tokens to discard redundant duplicates
    t_first = _extract_name_tokens(first_name_str)
    t_last = _extract_name_tokens(last_name_str)
    if t_first and t_last:
        if t_first.issubset(t_last):
            combined_name = last_name_str
        elif t_last.issubset(t_first):
            combined_name = first_name_str
        else:
            combined_name = f"{first_name_str} {last_name_str}".strip()
    else:
        combined_name = f"{first_name_str} {last_name_str}".strip()

    combined_name = deduplicate_phrase(combined_name)
    detected_company, detected_person = _split_clinic_and_person(combined_name)

    final_company = company_str or detected_company
    # Clear generic single-word profession labels from company
    if final_company and final_company.strip().lower() in GENERIC_PROFESSIONS:
        final_company = None

    title, final_first, final_last = (None, None, None)

    if detected_person:
        title, final_first, final_last = _split_person_name(detected_person)
    elif not combined_name and company_str:
        final_company = company_str

    # Build automated personalized salutations for templates
    salutation = "Sehr geehrte Damen und Herren"
    if final_last:
        if title:
            salutation = f"Sehr geehrte(r) Frau/Herr {title} {final_last}"
        elif final_first:
            salutation = f"Guten Tag {final_first} {final_last}"
        else:
            salutation = f"Sehr geehrte(r) Frau/Herr {final_last}"
    elif final_company:
        salutation = f"Guten Tag Team {final_company}"

    custom = {}
    if title:
        custom["title"] = title
    if salutation:
        custom["salutation"] = salutation

    return {
        "first_name": final_first or (detected_person if not final_last else None),
        "last_name": final_last,
        "company": final_company,
        "custom_fields": custom,
    }
