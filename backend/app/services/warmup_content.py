import random

# Natural, non-promotional 1-to-1 business messages (clean UTF-8, no emoji, no spam triggers).
# Deliberately short and casual — mirrors how real professionals email each other.
WARMUP_STARTERS: list[tuple[str, str]] = [
    (
        "Kurze Rückfrage zum Termin",
        "Hallo,\n\npasst dir Dienstagvormittag gegen 10:30 Uhr für ein kurzes Telefonat?\n"
        "Ich wollte nur die offenen Punkte kurz durchgehen.\n\nViele Grüße",
    ),
    (
        "Unterlagen vom Meeting",
        "Guten Tag,\n\nvielen Dank nochmal für das angenehme Gespräch gestern.\n"
        "Haben Sie die Zusammenfassung schon durchsehen können?\n\nBeste Grüße",
    ),
    (
        "Abstimmung Zeitplan",
        "Hallo,\n\nwir planen gerade die Termine für nächsten Monat.\n"
        "Welcher Tag passt bei euch grundsätzlich am besten für ein kurzes Update?\n\nViele Grüße",
    ),
    (
        "Rückmeldung zur Planung",
        "Guten Tag,\n\nkurze Frage zur aktuellen Planung: bleibt es beim vereinbarten Ablauf "
        "oder gibt es noch Änderungen von Ihrer Seite?\n\nFreundliche Grüße",
    ),
    (
        "Quick follow-up",
        "Hi,\n\nJust checking in — does Thursday afternoon still work for a quick call?\n"
        "Let me know what time suits you best.\n\nBest regards",
    ),
    (
        "Following up on our notes",
        "Hi,\n\nThanks for sending those details over earlier. Everything looks clear on our end.\n"
        "I'll confirm the final schedule tomorrow morning.\n\nThanks",
    ),
    (
        "Erreichbarkeit diese Woche",
        "Hallo,\n\nab wann bist du morgen telefonisch am besten erreichbar?\n"
        "Es geht nur um eine kurze Abstimmung von fünf Minuten.\n\nViele Grüße",
    ),
    (
        "Projektnotizen",
        "Hallo,\n\nich habe mir die Notizen von letzter Woche noch einmal angeschaut.\n"
        "Sollen wir Punkt 3 wie besprochen direkt so umsetzen?\n\nSchöne Grüße",
    ),
    (
        "Kurze Rückmeldung",
        "Guten Morgen,\n\nkann ich die Unterlagen noch heute Nachmittag bekommen?\n"
        "Ich brauche sie für das Meeting am Donnerstag.\n\nDanke und Grüße",
    ),
    (
        "Update from our side",
        "Hi,\n\nWanted to give you a quick update — we reviewed everything and it looks good.\n"
        "No blockers on our end. Talk soon.\n\nBest",
    ),
]

WARMUP_REPLIES: list[str] = [
    "Hallo,\n\nja, das passt sehr gut! Ich trage es direkt ein.\n\nViele Grüße",
    "Guten Tag,\n\nvielen Dank für die Nachricht. Das sieht stimmig aus. Bis dann!\n\nBeste Grüße",
    "Hi,\n\nYes, that works well. Let's keep that time.\n\nBest regards",
    "Hallo,\n\ndanke für die schnelle Rückmeldung! Passt perfekt.\n\nSchöne Grüße",
    "Guten Tag,\n\ngerne — zwischen 10 und 12 Uhr bin ich am besten erreichbar.\n\nFreundliche Grüße",
    "Hi,\n\nSounds good, I'll put it in my calendar. Talk Thursday.\n\nThanks",
    "Hallo,\n\nkurze Rückmeldung: alles soweit klar bei mir. Bis zum Termin!\n\nGrüße",
]


def pick_warmup_email() -> tuple[str, str]:
    """Return a randomized (subject, body_text) pair for a natural warmup message."""
    return random.choice(WARMUP_STARTERS)


def pick_warmup_reply(original_subject: str) -> tuple[str, str]:
    """Return a natural thread-reply subject and body."""
    subj = original_subject if original_subject.lower().startswith("re:") else f"Re: {original_subject}"
    return subj, random.choice(WARMUP_REPLIES)
