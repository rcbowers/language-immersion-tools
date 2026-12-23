"""Shared card data and note-sentence formatting for every immersion mode."""

from dataclasses import dataclass, field
from datetime import datetime
import re
import threading


def source_tag(label: str) -> str:
    cleaned = re.sub(r"\s+", "_", label.strip())
    return f"source:{cleaned}" if cleaned else ""


@dataclass
class MiningCard:
    word: str
    sentence: str
    translation: str
    source_name: str = ""
    source_type: str = ""
    location: str = ""
    tags: list[str] = field(default_factory=list)
    word_span: tuple[int, int] | None = None

    @property
    def usable(self) -> bool:
        translation = self.translation.strip()
        return bool(
            (self.sentence.strip() or self.word.strip())
            and translation
            and translation != "translating..."
            and not translation.startswith("Translation error:")
        )

    def queue_payload(self) -> dict:
        payload = {
            "sentence": self.sentence or self.word,
            "word": self.word,
            "translation": self.translation.strip(),
            "source_name": self.source_name,
            "source_type": self.source_type,
            "location": self.location,
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "status": "queued",
        }
        if self.tags:
            payload["tags"] = list(self.tags)
        if self.word_span:
            payload["word_span"] = list(self.word_span)
        return payload


class SentenceCounter:
    def __init__(self):
        self._counts: dict[str, int] = {}
        self._lock = threading.Lock()

    def __call__(self, sentence: str) -> str:
        with self._lock:
            count = self._counts.get(sentence, 0) + 1
            self._counts[sentence] = count
        return sentence if count == 1 else f"{sentence} ({count})"

    def release(self, sentence: str) -> None:
        """Give back a number taken for a card that was not added."""
        with self._lock:
            if self._counts.get(sentence, 0) > 0:
                self._counts[sentence] -= 1
