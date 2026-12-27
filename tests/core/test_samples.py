"""The bundled stories open as books, in every language."""

from __future__ import annotations

import pytest

from immersion_app.core import samples
from immersion_app.core.language_config import list_language_codes
from immersion_app.core.pdf_service import PDFService


@pytest.mark.parametrize("language", list_language_codes())
def test_every_language_has_a_story_that_opens(language, tmp_path, monkeypatch, qapp):
    monkeypatch.setattr(samples, "SAMPLE_DIR", tmp_path / "samples")
    path = samples.sample_path(language)
    assert samples.sample_path(language) == path and [p.name for p in path.parent.iterdir()] == [path.name]
    assert not set(path.name) & set('<>:"/\\|?*')  # Windows can't save these
    service = PDFService()
    service.load_document(str(path))
    try:
        text = service.doc[0].get_text()
        assert text.split("\n")[0].strip() == samples.sample_title(language) and len(text) > 200
    finally:
        service.close_document()
