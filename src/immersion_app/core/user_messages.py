"""Plain-language versions of technical errors and card results."""

from __future__ import annotations

_OFFLINE = (
    "name or service not known", "name resolution", "getaddrinfo", "nodename nor servname",
    "network is unreachable", "no route to host", "all connection attempts failed", "connection refused",
    "timed out", "timeout", "connecterror", "connection reset", "no address associated",
)
_BUSY = ("429", "too many requests", "rate limit")


def is_busy_error(message: str) -> bool:
    """Whether an online service is refusing requests because there were too many."""
    return any(sign in (message or "").lower() for sign in (*_BUSY, "refusing requests"))


def explain_translation_error(message: str) -> str:
    """One or two short sentences saying what went wrong and what to do about it."""
    text = (message or "").strip()
    if '"Translate into" are both' in text:
        return text  # already written for the user
    if "DeepL" in text:
        return text[text.index("DeepL"):].rstrip(")")  # written for the user by the DeepL backend
    # With automatic translation the online attempt comes last and decides what can be done.
    marker = "online fallback failed ("
    combined = marker in text
    cause = (text.split(marker, 1)[1].rstrip(")") if combined else text).lower()
    if not combined and "no offline language pack" in cause:
        return "There is no offline language pack for these languages yet. Download it in Settings, or allow online translation there."
    if any(sign in cause for sign in _BUSY):
        return ("Google Translate is refusing requests for the moment. Wait a few minutes, "
                "or download the offline language pack in Settings.")
    # googletrans raises timeouts without any text.
    if any(sign in cause for sign in _OFFLINE) or (combined and not cause.strip()):
        if combined:
            return "Can't reach Google Translate, and offline translation isn't available. Check your internet, then retry."
        return "Can't reach Google Translate. Check your internet, then retry."
    return "This couldn't be translated. Retry, or press Edit to type a translation yourself."


def explain_card_problem(message: str) -> str:
    """Why a card could not be added to Anki right away."""
    text = (message or "").strip()
    lowered = text.lower()
    if "failed to connect" in lowered or "ankiconnect at" in lowered:
        return "Anki isn't reachable"
    if "deck was not found" in lowered:
        return "The deck doesn't exist in Anki"
    if "model was not found" in lowered:
        return "The note type doesn't exist in Anki"
    if "duplicate" in lowered:
        return "Anki already has this card"
    return text.removeprefix("AnkiConnect error:").strip()


def card_summary(payload: dict, *, deck: str = "", reason: str = "") -> str:
    """Body of the message shown after making a card: word, translation, and deck or reason."""
    word = str(payload.get("word") or "").strip() or "Whole sentence"
    lines = [f"{word} → {str(payload.get('translation') or '').strip()}"]
    if deck:
        lines.append(f"Deck: {deck}")
    if reason:
        lines.append(explain_card_problem(reason))
    return "\n".join(lines)
