"""핵심 추출: the templates, the marks they leave on the page, and the reader (§4d.5)."""

from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

from tests.test_review import FakeEngine, _layout, _pages, _wait


def _answer(kind: str, *, source: int = 2) -> dict:
    from paper_saver.core.extract import METHOD, template

    def filled(items) -> dict:  # type: ignore[no-untyped-def]
        return {item.key: [{"text": f"{item.key} 내용", "sources": [source]}] for item in items}

    answer: dict = {"items": filled(template(kind))}
    if kind == "extract":
        answer |= {"study_type": "ai_ml", "method_detail": filled(METHOD)}
    return answer


def _markdown(kind: str, answer: dict) -> str:
    from paper_saver.core.review import paper_text, review_markdown

    layout = _layout()
    _, numbering = paper_text(layout)
    return review_markdown(kind, answer, numbering=numbering, page_of=_pages(layout).get, title="Attn")


def test_every_item_of_the_template_has_its_heading() -> None:
    from paper_saver.core.extract import FULL, METHOD, NOT_FOUND, QUICK, item_of

    assert (len(FULL), len(METHOD), len(QUICK)) == (21, 10, 10)
    answer = _answer("extract")
    answer["items"]["future_work"] = []
    text = _markdown("extract", answer)
    assert "## 1. Bibliographic Information (서지 정보)\n- bibliographic 내용 [p.1](ref:p0b2s1)" in text
    assert f"## 19. Future Work (후속 연구)\n- {NOT_FOUND}\n" in text  # said, not left out
    assert "## Methodology 세부 — AI/ML 연구" in text and "### 8. Ablation Study" in text
    for item in (*FULL, *METHOD, *QUICK):
        found = item_of(f"3. {item.heading}")
        assert found is not None and found.name == item.name and found.group == item.group
    assert _markdown("extract_quick", _answer("extract_quick")).count("\n## ") == 10


def test_a_missing_or_mostly_empty_template_is_refused() -> None:
    from paper_saver.core.review import ReviewFormatError

    missing = _answer("extract_quick")
    del missing["items"]["gap"]
    with pytest.raises(ReviewFormatError, match="gap"):
        _markdown("extract_quick", missing)
    empty = _answer("extract_quick")
    for key in list(empty["items"])[2:]:
        empty["items"][key] = []
    with pytest.raises(ReviewFormatError, match="2개만"):
        _markdown("extract_quick", empty)


def test_marks_come_from_the_evidence_of_each_item() -> None:
    from paper_saver.core.extract import extract_marks

    marks = extract_marks(
        "## 1. TL;DR (한 문장 요약)\n- 요약 [p.1](ref:a)\n\n## 7. Findings (주요 발견)\n- 수치 [p.1](ref:a,b)\n\n"
        "## 9. Critique (한계·비평)\n- 한계 [p.2](ref:c)\n- (평가) 작다 [p.2](ref:d)\n\n"
        "## 10. Relevance (내 연구와의 관련성)\n- (평가) 쓸 만함 [p.2](ref:e)\n\n## 내가 쓴 절\n- [p.3](ref:f)\n"
    )
    # The TL;DR yields to what is more exact; judgements and own sections mark nothing.
    assert {key: [i.key for i in items] for key, items in marks.items()} == {
        "a": ["findings", "tldr"], "b": ["findings"], "c": ["critique"],
    }


def test_the_prompt_carries_the_template_and_the_readers_research() -> None:
    from paper_saver.core.extract import QUICK
    from paper_saver.translate.review import SCHEMAS, review_prompt, review_request

    request = review_request("extract_quick", "Attn", _layout(), lecture=True, research="EEG 감정 인식")
    prompt = review_prompt(request)
    assert not request.lecture and "[독자의 연구] EEG 감정 인식" in prompt
    assert all(f"- {item.key}: {item.name}" in prompt for item in QUICK)
    assert "알려 주지 않았습니다" in review_prompt(review_request("extract", "Attn", _layout()))
    assert "독자의 연구" not in review_prompt(review_request("one_page", "Attn", _layout(), research="EEG"))
    assert len(SCHEMAS["extract"]["properties"]["items"]["required"]) == 21


def test_html_shows_each_items_colour() -> None:
    from paper_saver.core.extract import GROUPS
    from paper_saver.render.review import review_html

    html, _ = review_html("## 7. Findings (주요 발견)\n- 수치 [p.1](ref:a)\n", "extract_quick")
    assert GROUPS["results"][1] in html
    assert GROUPS["results"][1] not in review_html("## Findings\n- 수치 [p.1](ref:a)\n", "one_page")[0]


@pytest.fixture
def opened(qapp, tmp_path: Path, two_column_pdf: Path, monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from paper_saver.config import Settings
    from paper_saver.ui.main_window import MainWindow, _prepare

    settings = Settings(tmp_path / "settings.json")
    settings.set("projects_dir", str(tmp_path / "projects"))
    settings.set("auto_translate", False)
    window = MainWindow(settings)
    window.resize(1400, 900)
    window.show()
    result = _prepare(two_column_pdf, None, settings.projects_dir)(threading.Event(), lambda _m: None)

    def open_paper():  # type: ignore[no-untyped-def]
        window._opened(result)
        qapp.processEvents()
        return window.reader

    yield window, settings, open_paper
    window.close()


def test_extracting_marks_the_pages_and_leaves_the_readers_pen(qapp, opened) -> None:  # type: ignore[no-untyped-def]
    from PySide6.QtGui import QColor

    from paper_saver.core.extract import GROUPS

    _window, settings, open_paper = opened
    reader = open_paper()
    ids = [s.id for _, _, s in reader.session.layout.sentences()]
    engine = FakeEngine([json.dumps(_answer("extract_quick")), json.dumps(_answer("extract", source=3))])
    reader._engine_provider = lambda: engine
    reader.set_pane_mode("right", "extract")
    left, right = reader.review_panels["left"], reader.review_panels["right"]
    assert right.kind == "extract" and not right.mode_buttons["paper"].isVisible()
    right.depth_buttons["extract_quick"].click()
    assert right.kind == "extract_quick" and reader.review_store.extract_kind == "extract_quick"

    right.make_button.click()
    _wait(qapp, lambda: reader.review_store.get("extract_quick") is not None and not right._generating)
    marked = next(iter(reader._extracted))
    colour = QColor(GROUPS["problem"][1])
    for canvas in (reader.left, reader.right):
        assert canvas._marks[marked].name() == colour.name()
    assert not reader.session.project.highlights.items  # GPT's marks are not the reader's
    reader._on_hover(marked)
    assert "Problem" in reader.left.toolTip()
    reader._on_hover("")
    assert reader.left.toolTip() == ""

    # The reader's pen wins, and comes off again to GPT's colour.
    reader.highlight(marked, "#123456")
    assert reader.left._marks[marked].name() == "#123456"
    reader.highlight(marked, None)
    assert reader.left._marks[marked].name() == colour.name()

    right.marks_box.click()
    assert not reader.left._marks and settings.get("extract_marks") is False
    right.marks_box.click()
    assert marked in reader.left._marks

    # The other depth is its own document, with its own marks; both panes follow.
    reader.set_pane_mode("left", "extract")
    left.depth_buttons["extract"].click()
    assert right.kind == "extract" and not reader.left._marks
    reader.generate_review("extract")
    _wait(qapp, lambda: reader.review_store.get("extract") is not None and not right._generating)
    assert set(reader._extracted) != {marked} and set(reader._extracted) <= set(ids)
    right.depth_buttons["extract_quick"].click()
    assert set(reader._extracted) == {marked} and left.kind == "extract_quick"

    # Taking the evidence out of the text takes the mark off the page.
    right.set_editing(True)
    right.editor.setPlainText("## 2. Problem (문제)\n- 근거 없음\n")
    right.flush()
    assert not reader.left._marks


@pytest.mark.parametrize("consented", [True, False])
def test_a_new_paper_is_extracted_on_opening_if_asked(qapp, opened, monkeypatch, consented) -> None:  # type: ignore[no-untyped-def]
    window, settings, open_paper = opened
    settings.set("auto_extract", True)
    settings.set("extract_kind", "extract_quick")
    settings.translation_enabled = consented
    engine = FakeEngine([json.dumps(_answer("extract_quick"))])
    asked = []
    monkeypatch.setattr(type(window), "engine", lambda _self, **_kw: asked.append(1) or engine)
    reader = open_paper()
    if not consented:
        assert not asked and reader.pane_mode("right") == "translation"
        return
    assert reader.pane_mode("right") == "extract"
    _wait(qapp, lambda: bool(reader._extracted))
    assert not reader.auto_extract()  # already taken apart
