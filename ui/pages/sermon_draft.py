"""DBMA — 설교문 작성 워크숍 페이지 (Phase 1).

본문/주제 입력 → 넓은 범위 검색 → 개요 생성 → 사용자 검토·수정 →
승인된 대지별 확장 생성 → 최종 초안 조립.

설계 근거: docs/agents/c1/DBMA-SERMON-DRAFT-Phase1-Design-Review.md
- 검색: QueryProcessor.process()를 k만 넓혀서 단일 호출 (ADR-001 준수,
  core/retrieval.py 변경 없음).
- 상태: st.session_state["sermon_draft_state"] 딕셔너리, status 필드로
  단계 전이 관리 (설계 문서 Q2).
- 생성: core/generation.py::SermonDraftService (GenerationService와
  별도, 조합 방식 — 설계 문서 Q4).
- 문체 참고: TSU 스키마 변경 없이 file_scope 다중 선택 UI를 그대로
  재사용 (설계 문서 Q3의 "sermon_type 메타데이터" 대안 — CUE가 §4 열린
  질문 답변 시 스키마 변경 없는 쪽으로 단순화함).
"""

import streamlit as st
import logging
import re

logger = logging.getLogger(__name__)

from ui.pages._base import BasePage
from ui.theme.colors import THEME
from core.retrieval import QueryProcessor
from core.query_translation_llm import corpus_language_notice
from core.generation import SermonDraftService, SermonOutline, SERMON_FORMATS
from core.sermon.bible_books import BIBLE_BOOKS
from core.sermon.doctrine_filter import check as doctrine_check
from dataclasses import asdict
from core.sermon_artifact import SermonArtifact, generate_sermon_id, save_sermon_artifact
# TLI interface via factory — UI MUST NOT import hunspell_adapter directly
from core.tli.spell_engine import create_spell_engine
from ui.state.query_processor import get_shared_query_processor
from ui.components.passage_commentary_panel import render_passage_commentary_panel
from ui.pages.chat import _render_claim_guard_warning

_CANDIDATE_K = 20  # 설교 개요용 넓은 후보군 — Chat(k=3~5)보다 크게

_STATUS_HAS_OUTLINE = {"outline_generated", "reviewing", "approved", "expanding", "draft_complete"}
_STATUS_HAS_EXPANSION = {"approved", "expanding", "draft_complete"}

# [B-1, 배포 차단 항목 — NAE_FREE_DISTRIBUTION_PLAN_v1.md §6] 자료 0건일 때
# 설교 생성을 막는 안전장치. 근거 없이 LLM이 설교 원고를 지어내면 목회자가
# 그것을 강단에서 그대로 쓸 수 있어 피해가 되돌릴 수 없다 — §5.1 예화 생성
# 금지 원칙과 같은 계열의 제약이다. 기준은 ui/pages/chat.py의
# _NO_EVIDENCE_HOLD_TEXT(P0-6 유보응답)와 동일하게 "검색 결과 0건"을 하드
# 게이트로 쓴다 — 결과는 있으나 점수만 낮은 경우는 여기서 막지 않는다.
_SERMON_NO_EVIDENCE_TEXT = (
    "현재 등록된 자료에서 이 본문/주제와 관련된 근거를 찾지 못해 개요를 "
    "생성하지 않았습니다.\n\n"
    "이 앱은 등록·처리된 자료에 근거해서만 설교 개요를 작성하도록 설계되어 "
    "있어, 관련 자료가 없을 때는 일반 지식만으로 원고를 지어내지 않습니다. "
    "서재에 관련 자료를 추가하거나, 본문/주제를 다르게 표현해 다시 "
    "시도해 주세요."
)


def _apply_sermon_draft_styles() -> None:
    """설교 준비 Stitch 화면 스타일 — 노트 카드, 원고 카드, 확장 대지 카드.

    UX-006 Deliverable 3 — Accessibility 보완 (2026-08-20):
    - textarea/input focus 표시 추가 (outline + box-shadow)
    """
    st.markdown(
        f"""
        <style>
        div[data-testid="stTextArea"] textarea,
        div[data-testid="stTextInput"] input {{
            border-radius: 10px !important;
            border-color: {THEME.BORDER_MEDIUM} !important;
        }}
        div[data-testid="stTextArea"] textarea:focus,
        div[data-testid="stTextInput"] input:focus {{
            border-color: {THEME.BRAND_PRIMARY} !important;
            box-shadow: 0 0 0 4px {THEME.BRAND_PRIMARY}33 !important;
            outline: 2px solid {THEME.BRAND_PRIMARY} !important;
        }}
        div[data-testid="stExpander"] {{
            border: 1px solid {THEME.BORDER_LIGHT} !important;
            border-radius: 8px !important;
        }}
        div[data-testid="stVerticalBlockBorderWrapper"] {{
            border-radius: 8px !important;
            border-color: {THEME.BORDER_LIGHT} !important;
            background: {THEME.BG_SURFACE};
        }}
        div[data-testid="stVerticalBlockBorderWrapper"] p,
        div[data-testid="stVerticalBlockBorderWrapper"] li {{
            font-family: 'Source Serif 4', serif;
            line-height: 1.8;
            color: {THEME.TEXT_PRIMARY};
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_sermon_draft_page() -> None:
    """Render the DBMA Sermon Draft workshop page."""
    _apply_sermon_draft_styles()
    page = BasePage(title="설교문 작성", icon="menu_book")
    page.render_header()

    _init_state()
    state = st.session_state["sermon_draft_state"]

    page.render_section("1단계: 본문과 주제", icon="menu_book")
    _render_input_step()

    if state["status"] in _STATUS_HAS_OUTLINE and state["outline"] is not None:
        page.render_section("2단계: 개요 검토", icon="list_alt")
        _render_outline_step()

    if state["status"] in _STATUS_HAS_EXPANSION:
        page.render_section("3단계: 본문 확장", icon="edit_note")
        _render_expansion_step()

    page.render_footer()


def _init_state() -> None:
    if "sermon_draft_state" not in st.session_state:
        st.session_state["sermon_draft_state"] = {
            "status": "input",
            "scripture_and_theme": "",
            "style_files": [],
            "sermon_format": SERMON_FORMATS[0],  # "주제설교"
            "outline": None,  # SermonOutline
            "candidates": [],  # list[RankedCandidate] — [자료N] 인용용 원본
            "expanded": {},  # point_index(int) -> str
            "expanded_claim_guard": {},  # point_index(int) -> ClaimGuardResult | None
        }


def _get_processor() -> QueryProcessor:
    # [일관성] Chat/Research와 동일한 세션 공유 QueryProcessor — 별도
    # RetrievalEngine 인스턴스를 만들지 않는다 (One Retrieval Engine).
    return get_shared_query_processor()


def _get_service() -> SermonDraftService:
    if "sermon_draft_service" not in st.session_state:
        st.session_state["sermon_draft_service"] = SermonDraftService()
    return st.session_state["sermon_draft_service"]


def _render_book_coverage_buttons() -> None:
    """[2026-07-21] 66권 성경 이름 버튼 — 코퍼스에 실제 임베딩된 서로 다른
    원본 문서(주석서 등) 개수를 각 버튼에 표시한다. 클릭하면 본문 입력란
    (아래 st.form의 scripture_and_theme)에 그 책 이름이 채워진다.

    core/sermon/bible_books.py(정규 66권 목록, query_enhancements.py의
    오탈자 있는 별칭 테이블과 별개) + RetrievalEngine.book_coverage()
    (TSU 코퍼스를 읽기 전용으로 집계, 새 검색 경로 없음 — ADR-001 준수)로
    구성했다. 문서가 늘어나면(재처리·신규 업로드) 숫자가 자동으로
    갱신된다 — 하드코딩된 값이 아니다.

    버튼은 st.form 밖에 있어야 한다(Streamlit 제약 — st.button은 form
    안에서 즉시 클릭 반응하지 않음, st.form_submit_button만 가능)."""
    coverage = _get_processor().engine.book_coverage()
    with st.expander("전체 성경 이름 (책마다 등록된 자료 수)", icon=":material/menu_book:"):
        cols = st.columns(6)
        for i, (name, book_id) in enumerate(BIBLE_BOOKS):
            count = coverage.get(book_id, 0)
            with cols[i % 6]:
                if st.button(f"{name} {count}", key=f"book_btn_{book_id}", use_container_width=True):
                    st.session_state["sermon_draft_state"]["scripture_and_theme"] = name
                    # [버그 수정 2026-07-21] _render_input_step()의 text_area가
                    # value=와 key=를 동시에 쓴다 — Streamlit은 위젯이 이미
                    # 한 번 렌더링된 뒤에는 key로 저장된 session_state 값을
                    # value=보다 우선한다. 그래서 state["scripture_and_theme"]만
                    # 바꾸면 rerun 후에도 텍스트 영역이 비어있는 채로 남는다
                    # (실사용 재현 확인). 위젯의 실제 키에도 같이 써야 한다.
                    st.session_state["sermon_input_text"] = name
                    st.rerun()


def _render_input_step() -> None:
    """[버그 수정] 이 3개 위젯을 st.form 없이 개별 렌더링했을 때, 텍스트를
    입력한 뒤 blur(포커스 이탈)하기 전에 라디오/멀티셀렉트를 건드리면
    Streamlit이 textarea의 커밋 안 된 이전 값(빈 문자열)으로 스크립트를
    재실행해 "개요 생성" 버튼이 계속 비활성 상태로 보이는 문제가 있었다
    (실사용 재현 확인). st.form은 제출(submit) 시점에만 재실행하고 그때
    모든 위젯 값을 한 번에 확정해서 가져오므로, 위젯 간 상호작용 순서와
    무관하게 항상 최신 텍스트를 읽는다."""
    state = st.session_state["sermon_draft_state"]
    files = _get_processor().engine.list_source_files()

    _render_book_coverage_buttons()

    # [ADR-031 §9 연동] 입력한 본문 구절에 대한 내서재 근거 해설을 참고용
    # 접이식 패널로 노출한다. st.form 밖에서 렌더해야 버튼이 즉시 동작한다
    # (_render_book_coverage_buttons 와 동일 제약). 개요·확장 생성 경로는
    # 무변경 — 순수 부가 참고.
    render_passage_commentary_panel(
        st.session_state.get("sermon_input_text", state["scripture_and_theme"]),
        key_prefix="sermon_draft",
    )

    with st.form("sermon_input_form"):
        scripture_and_theme = st.text_area(
            "본문 성경 구절과 설교 주제",
            value=state["scripture_and_theme"],
            placeholder="예: 로마서 5:1-5, 고난 중의 소망",
            height=80,
            key="sermon_input_text",
        )

        sermon_format = st.radio(
            "설교 형식",
            options=SERMON_FORMATS,
            horizontal=True,
            help="주제설교: 대지를 신학적 주제 단위로 재구성. 강해설교: 대지가 본문의 절 순서를 그대로 따라가며 주해.",
            key="sermon_format_radio",
        )

        style_files = st.multiselect(
            "문체 참고용 과거 설교문 (선택, 최대 3개)",
            options=files,
            default=[f for f in state["style_files"] if f in files],
            help="선택한 파일의 어투만 확장 단계에서 참고합니다 — 내용 근거로는 쓰이지 않습니다.",
            max_selections=3,
        )

        fidelity_trial = st.checkbox("본문 충실성 지침 시험", value=state.get("fidelity_trial", False))
        submitted = st.form_submit_button("개요 생성", type="primary", icon=":material/edit_note:", use_container_width=True)

    if submitted:
        if not scripture_and_theme.strip():
            st.warning("본문 성경 구절과 설교 주제를 입력하세요.")
        else:
            _generate_outline(scripture_and_theme.strip(), style_files, sermon_format, fidelity_trial)


def _generate_outline(scripture_and_theme: str, style_files: list[str], sermon_format: str, fidelity_trial: bool = False) -> None:
    state = st.session_state["sermon_draft_state"]
    processor = _get_processor()
    service = _get_service()

    with st.spinner("자료를 검색하고 개요를 작성하는 중..."):
        try:
            response = processor.process(scripture_and_theme, query_id="sermon-draft", k=_CANDIDATE_K)
        except Exception as e:
            logger.exception("Sermon draft search failed")
            st.error("검색 중 문제가 있었습니다. 다시 시도해주세요.")
            return

        # [B-1] 자료 0건이면 여기서 멈춘다 — service.generate_outline()을
        # 아예 호출하지 않으므로 Ollama도 호출되지 않는다. 이것은 오류가
        # 아니라 정상 종료 상태다(§5.1과 동일한 원칙).
        if not response.top_k_results:
            logger.info(
                "[sermon_draft] no evidence for scripture_and_theme=%r → hold",
                scripture_and_theme[:50],
            )
            st.warning(
                _SERMON_NO_EVIDENCE_TEXT
                + corpus_language_notice(getattr(getattr(processor, "engine", None), "tsus", None))
            )
            return

        outline, error = service.generate_outline(
            scripture_and_theme, response.top_k_results, sermon_format=sermon_format, fidelity_trial=fidelity_trial
        )

    if error:
        st.error(f"개요 생성 실패: {error}")
        return

    # [ADR-009 §Decision-4] Doctrine Filter — 사후·경고 전용, 생성 자체를
    # 막지 않는다. 실패해도(doctrine_check는 raise하지 않음) 개요 검토
    # 흐름은 그대로 진행된다.
    context_preview = "\n\n".join(c.content[:500] for c in response.top_k_results[:5])
    state["doctrine_report"] = doctrine_check(outline, context_preview)

    state["scripture_and_theme"] = scripture_and_theme
    state["style_files"] = style_files
    state["sermon_format"] = sermon_format
    state["outline"] = outline
    state["candidates"] = response.top_k_results
    state["fidelity_trial"] = fidelity_trial
    state["sentence_reviews"] = {}
    state["expanded"] = {}
    state["status"] = "outline_generated"
    st.rerun()


def _render_doctrine_warning() -> None:
    """[ADR-009 §Decision-4] 경고 배너만 — 점수화 없음, 생성 차단 없음.
    report가 없거나(구버전 세션 상태) 통과했으면 아무것도 표시하지 않는다
    (과잉 경고 방지, doctrine_filter.py의 "명백하지 않으면 침묵" 원칙과
    같은 톤)."""
    report = st.session_state["sermon_draft_state"].get("doctrine_report")
    if report is None or report.passed:
        return
    for w in report.warnings:
        st.warning(w)
    if report.flagged_categories:
        st.caption(f"관련 범주: {', '.join(report.flagged_categories)} · 신뢰도: {report.confidence}")


def _render_outline_claim_guard_warning() -> None:
    """개요 전체 텍스트에서 ClaimGuard가 위험 표현을 탐지했을 때 안내한다.
    Chat/Research의 _render_claim_guard_warning()과 동일한 신호
    (absolute_claim_blocked / scope_qualifier_required)만 표시 — 사후
    탐지 배너이며 생성 자체를 막지는 않는다(_render_doctrine_warning()과
    같은 톤)."""
    outline: SermonOutline = st.session_state["sermon_draft_state"]["outline"]
    result = getattr(outline, "claim_guard_result", None)
    if result and (result.absolute_claim_blocked or result.scope_qualifier_required):
        _render_claim_guard_warning(result)


def _render_candidate_review_report() -> None:
    """개요 생성 후 사용자에게 제시하는 검토 리포트 — 관련 자료의 유형 배지
    + 신뢰도 점수를 한눈에 보여준다. GAP §3-6 요구사항."""
    state = st.session_state["sermon_draft_state"]
    candidates = state.get("candidates", [])
    if not candidates:
        return

    st.divider()
    st.markdown(
        '<h4 style="margin:0.5rem 0 0.25rem 0;"><span class="material-symbols-outlined" style="font-size:18px; vertical-align:-3px;">fact_check</span> 관련 자료 검토 리포트</h4>',
        unsafe_allow_html=True,
    )
    st.caption(f"개요 생성에 사용된 자료 {len(candidates)}건")

    # 배지 스타일 매핑
    badge_styles = {
        "성경": f'background:{THEME.PRIMARY_CONTAINER};color:{THEME.TEXT_PRIMARY};',
        "책": f'background:{THEME.PRIMARY_FIXED};color:{THEME.TEXT_PRIMARY};',
        "신학자료": f'background:{THEME.SECONDARY_CONTAINER};color:{THEME.TEXT_PRIMARY};',
        "설교": f'background:{THEME.TERTIARY_CONTAINER};color:{THEME.TEXT_PRIMARY};',
    }

    total_score = 0.0
    for i, candidate in enumerate(candidates, 1):
        # doc_type 또는 source_label에서 배지 라벨 추론
        doc_type = getattr(candidate, "doc_type", None) or candidate.get("doc_type", "")
        source = getattr(candidate, "source", None) or candidate.get("source", "")
        score = getattr(candidate, "relevance_score", None) or candidate.get("score", 0.0)
        title = getattr(candidate, "title", None) or candidate.get("title", source or "출처 미상")

        # 배지 라벨 결정
        if doc_type in badge_styles:
            badge_label = doc_type
        elif "성경" in str(source) or "성경" in str(title):
            badge_label = "성경"
        elif "설교" in str(source) or "설교" in str(title):
            badge_label = "설교"
        else:
            badge_label = "신학자료"

        style = badge_styles.get(badge_label, f'background:{THEME.SECONDARY_CONTAINER};color:{THEME.TEXT_PRIMARY};')
        score_str = f"{score:.2f}" if isinstance(score, (int, float)) else "?"
        total_score += score if isinstance(score, (int, float)) else 0.0

        st.markdown(
            f'<div style="display:flex;align-items:center;gap:8px;padding:6px 0;">'
            f'<span style="font-size:11px;font-weight:700;padding:2px 8px;border-radius:4px;'
            f'{style};text-transform:uppercase;letter-spacing:0.03em;">{badge_label}</span>'
            f'<span style="font-weight:500;color:{THEME.TEXT_PRIMARY};font-size:13px;">{title}</span>'
            f'<span style="margin-left:auto;font-size:12px;color:{THEME.TEXT_SECONDARY};">신뢰도 {score_str}</span>'
            f'</div>',
            unsafe_allow_html=True,
        )

    avg = total_score / len(candidates) if candidates else 0.0
    st.caption(f"평균 신뢰도: {avg:.2f} · 자료 기반 개요가 생성되었습니다.")


def _render_outline_step() -> None:
    state = st.session_state["sermon_draft_state"]
    outline: SermonOutline = state["outline"]

    _render_doctrine_warning()
    _render_outline_claim_guard_warning()
    _render_candidate_review_report()
    st.caption(f"설교 형식: {state['sermon_format']}")
    title = st.text_input("제목", value=outline.title, key="sermon_outline_title")
    introduction = st.text_area("서론", value=outline.introduction, height=80, key="sermon_outline_intro")

    edited_points = []
    for i, point in enumerate(outline.points):
        edited_points.append(
            st.text_area(f"대지 {i + 1}", value=point, height=60, key=f"sermon_outline_point_{i}")
        )

    conclusion = st.text_area("결론", value=outline.conclusion, height=80, key="sermon_outline_conclusion")

    # §2.3 맞춤법 검사: "💾 수정 반영" 버튼 클릭 시 서론+대지+결론 전체 검사
    spell_errors: list[dict] = []
    if st.session_state.get("_spellcheck_pending_outline"):
        all_text = f"{title} {introduction} {' '.join(edited_points)} {conclusion}"
        _spell_engine = create_spell_engine()
        spell_errors = _spell_engine.check(all_text)
        if spell_errors:
            word_list = ", ".join(f"`{e['word']}`" for e in spell_errors[:10])
            st.warning(
                f"맞춤법 확인이 필요할 수 있는 단어 ({len(spell_errors)}개): {word_list}"
                f"\n오탐이면 각 단어 옆 '정상' 버튼을 클릭하면 사용자 사전에 추가됩니다."
            )
            for err in spell_errors[:10]:
                cols = st.columns([3, 1, 6])
                with cols[0]:
                    st.caption(f"`{err['word']}` (위치: {err['offset']})")
                with cols[1]:
                    if st.button("정상", icon=":material/check:", key=f"spell_ok_{err['word']}"):
                        _spell_engine.add_to_custom_dictionary(err["word"])
                        st.session_state["_spellcheck_pending_outline"] = False
                        st.rerun()
                with cols[2]:
                    if err["suggestions"]:
                        st.caption(f"추천: {', '.join(err['suggestions'][:3])}")

    col1, col2 = st.columns(2)
    with col1:
        if st.button("수정 반영", icon=":material/save:", use_container_width=True):
            # 맞춤법 검사 플래그 설정 (다음 render에서 check_korean_spelling 호출)
            st.session_state["_spellcheck_pending_outline"] = True
            state["outline"] = SermonOutline(
                title=title, introduction=introduction, points=edited_points, conclusion=conclusion
            )
            state["status"] = "reviewing"
            st.success("반영되었습니다.")
            st.rerun()
    with col2:
        if st.button("개요 승인 — 확장 단계로", type="primary", icon=":material/check_circle:", use_container_width=True):
            state["outline"] = SermonOutline(
                title=title, introduction=introduction, points=edited_points, conclusion=conclusion
            )
            state["status"] = "approved"
            st.rerun()


def _render_sentence_review(state, service, index):
    original = state["expanded"][index]
    prefix = f"sermon_polish_{index}"
    if st.checkbox("강단 한국어 윤문 · 문장별 검토", key=prefix + "_enabled"):
        passage = st.text_area("대조할 성경 본문 (절 번호 포함)", key=prefix + "_passage")
        spans = list(re.finditer(r"[^\n]+?(?:[.!?。！？]+[’”\"']*(?=\s|$)|(?=\n|$))", original))
        spans = [span for span in spans if span.group().strip()]
        if not spans:
            return
        number = st.selectbox("검토할 원문", range(len(spans)),
                              format_func=lambda n: spans[n].group().strip(), key=prefix + "_sentence")
        span = spans[number]
        sentence = span.group().strip()
        protected = st.text_input("유지할 원문 문구 (선택)", key=prefix + "_protected")
        review = state.setdefault("sentence_reviews", {})
        identity = (original, number, passage, protected)
        if st.button("윤문 후보 생성", key=prefix + "_generate"):
            review.pop(index, None)
            if protected and protected not in sentence:
                st.warning("유지할 문구는 선택한 원문에 있어야 합니다.")
            else:
                try:
                    review[index] = (identity, service.polish_sentence(sentence, passage, protected))
                except Exception as exc:
                    st.error(f"윤문 실패: {exc}")
        pending = review.get(index)
        if not pending or pending[0] != identity:
            return
        candidate = pending[1]
        if candidate == sentence:
            st.info("원문과 동일합니다.")
            return
        st.text("원문 · " + sentence)
        st.text("후보 · " + candidate)
        if protected and protected not in candidate:
            st.warning("후보에서 승인 문구가 누락되었습니다.")
        quotes = r'[“「"]([^”」"]+)[”」"]'
        if re.findall(quotes, sentence) != re.findall(quotes, candidate):
            st.warning("직접 인용이 변경되었습니다. 위 본문과 대조하세요.")
        if st.button("원문 유지", key=prefix + "_keep"):
            review.pop(index)
            st.rerun()
        if st.button("후보 채택", key=prefix + "_accept", disabled=bool(protected and protected not in candidate)):
            start = span.start() + len(span.group()) - len(span.group().lstrip())
            end = span.start() + len(span.group().rstrip())
            revised = original[:start] + candidate + original[end:]
            guard = service.review_revised_point(revised, state["candidates"])
            state["expanded"][index] = revised
            state["expanded_claim_guard"][index] = guard
            review.pop(index)
            st.rerun()


def _render_expansion_step() -> None:
    state = st.session_state["sermon_draft_state"]
    outline: SermonOutline = state["outline"]
    service = _get_service()

    if not outline.points:
        st.warning("승인된 대지가 없습니다 — 2단계에서 대지를 추가한 뒤 다시 승인하세요.")
        return

    # [B-1] 개요 단계에서 자료 0건이면 이미 차단되므로 정상 흐름에서는
    # candidates가 비지 않는다. 그래도 2차 방어선으로 남긴다 — expand_point()
    # 도 Ollama를 호출하는 지점이라 근거 없이 대지를 확장하면 안 된다.
    if not state["candidates"]:
        st.warning(
            _SERMON_NO_EVIDENCE_TEXT
            + corpus_language_notice(getattr(getattr(_get_processor(), "engine", None), "tsus", None))
        )
        return

    style_examples = _build_style_examples(state["style_files"])

    # §2.3 맞춤법 검사: 확장 단계에서도 검사
    spell_errors_expansion: list[dict] = []
    if st.session_state.get("_spellcheck_pending_expansion"):
        all_text_expansion = f"{state['scripture_and_theme']} " + " ".join(
            state["expanded"].get(i, "") for i in range(len(outline.points))
        )
        _spell_engine_exp = create_spell_engine()
        spell_errors_expansion = _spell_engine_exp.check(all_text_expansion)
        if spell_errors_expansion:
            word_list = ", ".join(f"`{e['word']}`" for e in spell_errors_expansion[:10])
            st.warning(
                f"맞춤법 확인이 필요할 수 있는 단어 ({len(spell_errors_expansion)}개): {word_list}"
                f"\n오탐이면 각 단어 옆 '정상' 버튼을 클릭하면 사용자 사전에 추가됩니다."
            )
            for err in spell_errors_expansion[:10]:
                cols = st.columns([3, 1, 6])
                with cols[0]:
                    st.caption(f"`{err['word']}` (위치: {err['offset']})")
                with cols[1]:
                    if st.button("정상", icon=":material/check:", key=f"spell_ok_exp_{err['word']}"):
                        _spell_engine_exp.add_to_custom_dictionary(err["word"])
                        st.session_state["_spellcheck_pending_expansion"] = False
                        st.rerun()
                with cols[2]:
                    if err["suggestions"]:
                        st.caption(f"추천: {', '.join(err['suggestions'][:3])}")

    for i, point in enumerate(outline.points):
        already_done = i in state["expanded"]
        with st.expander(f"대지 {i + 1}: {point[:40]}", expanded=not already_done):
            if already_done:
                st.markdown(state["expanded"][i])
                cg_result = state["expanded_claim_guard"].get(i)
                if cg_result and (
                    cg_result.absolute_claim_blocked or cg_result.scope_qualifier_required
                ):
                    _render_claim_guard_warning(cg_result)
                _render_sentence_review(state, service, i)
                if st.button("다시 생성", icon=":material/refresh:", key=f"sermon_regen_{i}"):
                    state.get("sentence_reviews", {}).pop(i, None)
                    del state["expanded"][i]
                    state["expanded_claim_guard"].pop(i, None)
                    st.rerun()
            else:
                if st.button("이 대지 확장하기", icon=":material/edit:", key=f"sermon_expand_{i}"):
                    with st.spinner("작성 중..."):
                        text, error, claim_guard_result = service.expand_point(
                            point,
                            state["scripture_and_theme"],
                            state["candidates"],
                            style_examples,
                            sermon_format=state["sermon_format"],
                            fidelity_trial=state.get("fidelity_trial", False),
                        )
                    if error:
                        st.error(f"생성 실패: {error}")
                    else:
                        state["expanded"][i] = text
                        state["expanded_claim_guard"][i] = claim_guard_result
                        state["status"] = "expanding"
                        st.rerun()

    if outline.points and len(state["expanded"]) == len(outline.points):
        state["status"] = "draft_complete"
        st.divider()
        st.markdown(
            '<h3><span class="material-symbols-outlined" style="font-size:22px; vertical-align:-4px;">description</span> 완성된 설교문 초안</h3>',
            unsafe_allow_html=True,
        )
        full_draft = _assemble_draft(outline, state["expanded"])
        with st.container(border=True):
            st.markdown(full_draft)
        # §2.3: 다운로드 전 맞춤법 검사 플래그 설정
        if spell_errors_expansion:
            st.warning(
                f"전체 설교문 맞춤법 확인 필요 ({len(spell_errors_expansion)}개): "
                + ", ".join(f"`{e['word']}`" for e in spell_errors_expansion[:10])
            )
        col_dl, col_save = st.columns(2)
        with col_dl:
            st.download_button(
                "⬇️ 다운로드 (.md)",
                data=full_draft,
                file_name="sermon_draft.md",
                mime="text/markdown",
                use_container_width=True,
            )
        with col_save:
            if st.button(
                "💾 저장 — 설교 보관함", type="primary", use_container_width=True, key="sermon_save_artifact"
            ):
                sermon_id = _save_current_artifact(outline, state)
                st.success(f"저장되었습니다 ({sermon_id}). '저장된 설교' 탭에서 다시 열 수 있습니다.")


def _build_style_examples(style_files: list[str]) -> str:
    """선택된 파일들의 본문 발췌를 합쳐 어투 참고용 문자열을 만든다.
    최대 3개, 각 400자 — 열린 질문 Q-A2 답변(내용이 아닌 어투 힌트라
    많을수록 좋은 게 아님)."""
    if not style_files:
        return ""
    engine = _get_processor().engine
    excerpts: list[str] = []
    for f in style_files[:3]:
        for tsu in engine.tsus:
            if tsu.get("source_file") == f:
                excerpts.append(tsu.get("content", "")[:400])
                break
    return "\n---\n".join(excerpts)


def _save_current_artifact(outline: SermonOutline, state: dict) -> str:
    """[P1, DBMA_SERMON_ARTIFACT_PIPELINE_DESIGN_v1.md §4] 완성된 설교
    상태를 SermonArtifact로 변환해 저장한다. candidate 본문은 저장하지
    않고 tsu_id만 남긴다 — TSU 데이터셋이 정본(설계 §4 설계 판단).
    groundedness는 P1에서 계산하지 않는다(설계 §6 — P1은 LLM 호출 없음)."""
    doctrine_report = state.get("doctrine_report")
    artifact = SermonArtifact(
        sermon_id=generate_sermon_id(),
        scripture_and_theme=state["scripture_and_theme"],
        sermon_format=state["sermon_format"],
        outline={
            "title": outline.title,
            "introduction": outline.introduction,
            "points": outline.points,
            "conclusion": outline.conclusion,
        },
        expanded={str(k): v for k, v in state["expanded"].items()},
        evidence={
            "candidate_tsu_ids": [c.tsu_id for c in state["candidates"]],
            "retrieval": {"k": _CANDIDATE_K, "query_id": "sermon-draft"},
        },
        doctrine_report=asdict(doctrine_report) if doctrine_report is not None else None,
        generation={"style_files": state["style_files"]},
    )
    save_sermon_artifact(artifact)
    return artifact.sermon_id


def _assemble_draft(outline: SermonOutline, expanded: dict) -> str:
    parts = [f"# {outline.title}", "", "## 서론", outline.introduction, ""]
    for i, point in enumerate(outline.points):
        parts.append(f"## 대지 {i + 1}: {point}")
        parts.append(expanded.get(i, ""))
        parts.append("")
    parts.append("## 결론")
    parts.append(outline.conclusion)
    return "\n".join(parts)
