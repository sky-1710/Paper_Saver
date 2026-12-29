"""핵심 추출: the fixed templates a paper is taken apart into (§4d.5).

Two of them: 상세, every question a careful reader asks of a paper with the
methodology broken down by the kind of study, and Quick, ten lines. The
documents are Markdown like the other reviews (``core.review``); what is
particular here is that the headings are known, so each sentence a document
cites can be marked on the page in the colour of what it is evidence for.

The marks are read out of the document every time and kept nowhere else: take
a citation out of the Markdown and its mark goes too, and the reader's own
highlights (``highlights.json``) are never touched.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

__all__ = [
    "EXTRACT_KINDS", "FULL", "GROUPS", "METHOD", "METHOD_TYPES", "NOT_FOUND", "QUICK", "Item",
    "extract_marks", "item_of", "template",
]

#: What a mark stands for: group -> (name, colour). A colour per item would be
#: twenty-one the eye cannot tell apart; the item's own name is in the tooltip.
GROUPS: dict[str, tuple[str, str]] = {
    "info": ("서지", "#90a4ae"),
    "problem": ("배경·문제", "#ff9800"),
    "idea": ("핵심 아이디어", "#ffd600"),
    "method": ("방법", "#42a5f5"),
    "setup": ("실험 설계", "#26c6da"),
    "results": ("결과", "#66bb6a"),
    "value": ("기여·의의", "#ab47bc"),
    "limits": ("한계·후속", "#ec407a"),
}


@dataclass(frozen=True)
class Item:
    #: The key in GPT's JSON.
    key: str
    #: The heading in the document, English first: it is what a heading is known by.
    name: str
    korean: str
    #: What GPT is asked to answer.
    question: str
    #: A key of :data:`GROUPS`; "" for a judgement, which marks nothing - its
    #: sentences are what it leans on, not what the paper says about it.
    group: str = ""

    @property
    def heading(self) -> str:
        return f"{self.name} ({self.korean})"


FULL: tuple[Item, ...] = (
    Item("bibliographic", "Bibliographic Information", "서지 정보", "논문 제목, 저자, 소속, 학회·저널, 출판 연도는?", "info"),
    Item("background", "Background", "배경", "어떤 연구 분야와 배경에서 출발했는가?", "problem"),
    Item("problem", "Problem Statement", "문제 정의", "해결하고자 하는 핵심 문제는 무엇인가?", "problem"),
    Item("motivation", "Motivation", "동기", "왜 이 문제를 해결해야 하는가?", "problem"),
    Item("gap", "Research Gap", "연구 공백", "기존 연구의 부족한 점은 무엇인가?", "problem"),
    Item("question", "Research Question / Hypothesis", "연구 질문·가설", "어떤 질문이나 가설을 검증하는가?", "problem"),
    Item("key_idea", "Key Idea", "핵심 아이디어", "문제 해결을 위한 핵심 아이디어는 무엇인가?", "idea"),
    Item("methodology", "Methodology", "연구 방법", "어떤 연구 방법과 절차를 사용했는가?", "method"),
    Item("system", "System / Framework", "시스템·프레임워크", "제안한 시스템, 모델 또는 프레임워크의 구조는 무엇인가?", "method"),
    Item("design", "Experimental Design", "실험 설계", "실험이 어떻게 설계되었는가?", "setup"),
    Item("dataset", "Dataset / Participants", "데이터셋·참여자", "어떤 데이터셋 또는 참여자를 사용했는가?", "setup"),
    Item("baseline", "Baseline / Control", "비교 대상", "무엇과 비교했는가?", "setup"),
    Item("metrics", "Evaluation Metrics", "평가 지표", "어떤 지표로 평가했는가?", "setup"),
    Item("results", "Results", "결과", "실험에서 어떤 결과(수치)가 나왔는가?", "results"),
    Item("findings", "Key Findings", "주요 발견", "결과를 통해 무엇을 발견했는가?", "results"),
    Item("contributions", "Contributions", "기여", "학문적·기술적 기여는 무엇인가?", "value"),
    Item("discussion", "Discussion", "논의", "결과가 의미하는 바와 시사점은 무엇인가?", "value"),
    Item("limitations", "Limitations", "한계", "연구의 한계는 무엇인가?", "limits"),
    Item("future_work", "Future Work", "후속 연구", "저자가 제안하는 후속 연구는 무엇인가?", "limits"),
    Item("critical_review", "Critical Review", "비평", "연구의 타당성, 독창성, 방법론에 대한 평가. 모든 항목을 \"(평가)\"로 시작"),
    Item("implications", "Research Implications", "내 연구에 적용", "독자의 연구에 적용할 수 있는 부분은 무엇인가? 모든 항목을 \"(평가)\"로 시작"),
)

#: The methodology again, by the kind of study: (HCI, AI/ML) in the question.
METHOD: tuple[Item, ...] = (
    Item("research_design", "Research Design", "연구 설계", "HCI: 사용자 연구, 인터뷰, 비교 실험 / AI·ML: 모델 실험, 벤치마크", "setup"),
    Item("participants_dataset", "Participants & Dataset", "참여자·데이터", "HCI: 참여자 수, 특성, 모집 조건 / AI·ML: 데이터셋 규모, 구성 및 분할", "setup"),
    Item("proposed_method", "Proposed Method", "제안 방법", "HCI: 인터랙션 및 시스템 설계 / AI·ML: 모델, 알고리즘, 학습 방법", "method"),
    Item("conditions", "Conditions / Baselines", "조건·비교군", "HCI: 실험 조건 및 대조군 / AI·ML: 비교 모델 및 기존 방법", "setup"),
    Item("procedure", "Procedure", "절차", "HCI: 사용자 실험 진행 절차 / AI·ML: 학습 및 추론 절차", "method"),
    Item("measures", "Metrics", "지표", "HCI: SUS, NASA-TLX, Task Time 등 / AI·ML: Accuracy, F1, Latency 등", "setup"),
    Item("analysis", "Analysis", "분석", "HCI: 통계 분석, Thematic Analysis / AI·ML: 정량 분석, 오류 분석", "setup"),
    Item("ablation", "Ablation Study", "구성요소별 효과", "HCI: 기능별 효과 비교 / AI·ML: 모델 구성요소별 효과 비교", "results"),
    Item("validity", "Validity", "타당성", "HCI: 내적·외적 타당성 / AI·ML: 일반화 가능성, 데이터 누출 여부", "limits"),
    Item("reproducibility", "Reproducibility", "재현성", "HCI: 실험 절차 및 시스템 공개 / AI·ML: 코드, 데이터, 하이퍼파라미터 공개", "method"),
)
METHOD_TYPES = {"hci": "HCI 연구", "ai_ml": "AI/ML 연구", "both": "HCI + AI/ML 연구", "other": "기타 연구"}

QUICK: tuple[Item, ...] = (
    Item("tldr", "TL;DR", "한 문장 요약", "논문 한 문장 요약. 항목은 하나만", "idea"),
    Item("problem", "Problem", "문제", "해결하려는 문제", "problem"),
    Item("motivation", "Motivation", "필요성", "연구의 필요성", "problem"),
    Item("gap", "Gap", "기존 연구의 한계", "기존 연구의 한계", "problem"),
    Item("method", "Method", "핵심 방법", "핵심 해결 방법", "method"),
    Item("evaluation", "Evaluation", "평가 방법", "평가 방법(데이터·참여자, 비교 대상, 지표)", "setup"),
    Item("findings", "Findings", "주요 발견", "주요 발견 및 수치", "results"),
    Item("contribution", "Contribution", "기여", "독창적인 기여", "value"),
    Item("critique", "Critique", "한계·비평", "저자가 밝힌 한계, 그리고 당신의 비평(비평은 \"(평가)\"로 시작)", "limits"),
    Item("relevance", "Relevance", "내 연구와의 관련성", "독자의 연구와의 관련성. 모든 항목을 \"(평가)\"로 시작"),
)

#: The two documents, by their key in ``core.review.KINDS``.
EXTRACT_KINDS = ("extract", "extract_quick")
#: What stands under an item the paper says nothing about.
NOT_FOUND = "본문에서 찾지 못함"

_BY_NAME = {item.name.lower(): item for item in (*FULL, *METHOD, *QUICK)}
_HEADING = re.compile(r"^#{1,6}\s+(.*?)\s*#*\s*$")
_REFS = re.compile(r"\]\(ref:([^)\s]*)\)")


def template(kind: str) -> tuple[Item, ...]:
    return QUICK if kind == "extract_quick" else FULL


def item_of(heading: str) -> Item | None:
    """The item a heading names, numbered or not, whatever follows in brackets."""
    name = re.sub(r"^\s*\d+\.\s*", "", heading).split("(")[0].strip().lower()
    return _BY_NAME.get(name)


def extract_marks(markdown: str) -> dict[str, list[Item]]:
    """Every sentence the document cites as evidence, and for which items.

    The first item is the one whose colour the sentence takes. The TL;DR
    comes last: it sums up sentences that each say something more exact.
    """
    marks: dict[str, list[Item]] = {}
    late: list[tuple[str, Item]] = []
    item: Item | None = None

    def add(sentence_id: str, found: Item) -> None:
        items = marks.setdefault(sentence_id, [])
        if found not in items:
            items.append(found)

    for line in markdown.splitlines():
        if heading := _HEADING.match(line):
            item = item_of(heading.group(1))
        # A judgement leans on its sentences; the paper does not say it there.
        if item is None or not item.group or line.lstrip("-*+ \t").startswith("(평가)"):
            continue
        for refs in _REFS.findall(line):
            for sentence_id in filter(None, refs.split(",")):
                if item.key == "tldr":
                    late.append((sentence_id, item))
                else:
                    add(sentence_id, item)
    for sentence_id, found in late:
        add(sentence_id, found)
    return marks
