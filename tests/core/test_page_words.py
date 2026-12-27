"""Japanese and Chinese words on a page: found, placed, selected and put in a sentence."""

from __future__ import annotations

import pytest

from immersion_app.core.page_words import SplitWord, text_of, whole_text
from immersion_app.core.pdf_service import PDFService
from immersion_app.core.tokenizer import tokenize
from tests.book_files import write_epub, write_pdf

NOVEL = ("<p>吾輩は<ruby>猫<rp>(</rp><rt>ねこ</rt><rp>)</rp></ruby>である。名前はまだ無い。"
         "どこで生れたかとんと<ruby>見当<rt>けんとう</rt></ruby>がつかぬ。</p>"
         "<p>「iPhoneを2020年に買いました！」と New York の友達が言った。</p>")


@pytest.fixture
def service(qapp):
    service = PDFService()
    yield service
    service.close_document()


def _page(service, path, language):
    service.load_document(path)
    return service.render_page(0, 1.0, split_language=language)


def _index(service, page):
    return {service.word_key(word): i for i, word in enumerate(page.word_order)}


@pytest.mark.parametrize("line, language, words", [
    ("他说他明天会来看我们。", "zh", "他 说 他 明天 会 来看 我们"),
    ("我在圖書館裡學習中文已經三年了。", "zh", "我 在 圖書館 裡 學習 中文 已經 三年 了"),
    ("你為什麼不早點告訴我?", "zh", "你 為什麼 不 早點 告訴 我"),
    ("2020年に買いました", "ja", "2020 年 に 買い まし た"),
])
def test_tokenizer(line, language, words):
    tokens = tokenize(line, language)
    assert [t.text for t in tokens] == words.split()
    assert all(line[t.start:t.end] == t.text for t in tokens)


def test_words_of_a_japanese_book(service, tmp_path):
    page = _page(service, write_epub(tmp_path / "a.epub", NOVEL), "ja")
    words = [whole_text(w) for w in page.word_order]
    assert words[:6] == ["吾輩", "は", "猫", "で", "ある", "。"]  # the reading ねこ is not in the text
    for word in ("見当", "iPhone", "2020", "友達"):
        assert word in words
    assert text_of([w for w in page.word_order if w.block == 1]) == "「iPhoneを2020年に買いました！」と New York の友達が言った。"
    cat, following = page.word_order[2], page.word_order[3]
    assert service.word_at_point(page.word_order, (cat.x0 + cat.x1) / 2, (cat.y0 + cat.y1) / 2) == cat
    assert following.x0 > cat.x1  # the reading stands between them


def test_context_is_the_sentence_and_the_word_is_located_in_it(service, tmp_path):
    page = _page(service, write_epub(tmp_path / "a.epub", NOVEL), "ja")
    name = next(w for w in page.word_order if w.text == "名前")
    assert service.context_and_span([name], page.line_map) == ("名前はまだ無い。", (0, 2))
    bought = [w for w in page.word_order if w.text in ("年", "に")]
    sentence, span = service.context_and_span(bought, page.line_map)
    assert sentence == "「iPhoneを2020年に買いました！」" and sentence[slice(*span)] == "年に"


def test_a_word_cut_by_a_line_end_is_one_word(service, tmp_path):
    page = _page(service, write_pdf(tmp_path / "a.pdf", ["私は毎日友", "達と勉強します。", "楽しい。"]), "ja")
    parts = [w for w in page.word_order if w.whole == "友達"]
    assert [w.text for w in parts] == ["友", "達"] and parts[0].y1 <= parts[1].y1 and parts[0].line != parts[1].line
    for hit in parts:
        selected, _anchor = service.resolve_selected_words(hit, False, None, page.word_order, _index(service, page))
        assert selected == parts
    assert len(service.merge_highlight_bboxes(parts)) == 2
    sentence, span = service.context_and_span(parts, page.line_map)
    assert sentence == "私は毎日友達と勉強します。" and sentence[slice(*span)] == "友達"


def test_shift_click_backwards_keeps_the_order_and_whole_words(service, tmp_path):
    page = _page(service, write_pdf(tmp_path / "a.pdf", ["私は毎日友", "達と勉強します。"]), "ja")
    index = _index(service, page)
    study = next(w for w in page.word_order if w.text == "勉強")
    tail = next(w for w in page.word_order if w.text == "達")
    _, anchor = service.resolve_selected_words(study, False, None, page.word_order, index)
    selected, _ = service.resolve_selected_words(tail, True, anchor, page.word_order, index)
    assert text_of(selected) == "友達と勉強"


def test_furigana_lines_in_a_pdf_are_left_out(service, tmp_path):
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 100), "日本の漢字は難しいです。", fontname="japan", fontsize=16)
    page.insert_text((98, 84), "かんじ", fontname="japan", fontsize=7)
    page.insert_text((50, 300), "注：これは小さい字です。", fontname="japan", fontsize=9)
    doc.save(tmp_path / "f.pdf")
    words = [w.text for w in _page(service, str(tmp_path / "f.pdf"), "ja").word_order]
    assert "漢字" in words and "かんじ" not in words
    assert "これ" in words  # small print is text


def test_chinese_pdf_and_pages_that_need_no_splitting(service, tmp_path):
    page = _page(service, write_pdf(tmp_path / "z.pdf", ["他说他明天会来看我们。"], "china-s"), "zh")
    assert [w.text for w in page.word_order] == ["他", "说", "他", "明天", "会", "来看", "我们", "。"]
    page = _page(service, write_pdf(tmp_path / "s.pdf", ["Hola, buenos dias."], "helv"), "ja")
    assert [w[4] for w in page.word_order] == ["Hola,", "buenos", "dias."]
    assert not any(isinstance(w, SplitWord) for w in page.words)
