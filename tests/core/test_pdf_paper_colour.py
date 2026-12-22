"""The page background takes the theme's paper colour while text keeps its own."""

import pymupdf
import pytest

from immersion_app.core.pdf_render_cache import PdfRenderCache
from immersion_app.core.pdf_service import PDFService


@pytest.fixture
def service(qapp, tmp_path):
    doc = pymupdf.open()
    page = doc.new_page()
    page.draw_rect(pymupdf.Rect(100, 100, 200, 200), color=(0, 0, 0), fill=(0, 0, 0))
    doc.save(tmp_path / "a.pdf")
    doc.close()
    service = PDFService()
    service.load_document(str(tmp_path / "a.pdf"))
    return service


def _pixel(result, x, y):
    offset = y * result.stride + x * 3
    return tuple(result.samples[offset:offset + 3])


@pytest.mark.parametrize("dark, paper, ink", [(False, 0xFBF6E9, (0, 0, 0)), (True, 0x181B22, (255, 255, 255))])
def test_paper_replaces_the_background_only(service, dark, paper, ink):
    result = service.render_page(0, 1.0, dark, paper)
    assert _pixel(result, 10, 10) == (paper >> 16, paper >> 8 & 255, paper & 255)
    assert _pixel(result, 150, 150) == ink


def test_without_paper_the_page_is_unchanged(service):
    assert _pixel(service.render_page(0, 1.0), 10, 10) == (255, 255, 255)


def test_cache_separates_paper_colours():
    keys = {PdfRenderCache.make_key("a.pdf", 0, 1.0, False, paper) for paper in (None, 0xFFFFFF, 0xFBF6E9)}
    assert len(keys) == 3
