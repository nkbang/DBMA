"""설교 연구 세션의 발췌 비교와 사용자 요청에 따른 Markdown 내보내기."""

import streamlit as st

from core.document_detail import get_document_detail


def filter_materials(materials, query):
    terms = query.casefold().split()
    fields = ("source_label", "author", "source_title", "verse_mapping", "excerpt")
    return [m for m in materials if all(
        term in " ".join(str(m.get(k) or "") for k in fields).casefold()
        for term in terms
    )]


def source_line(m):
    fields = ("author", "source_title", "source_label", "verse_mapping")
    return " · ".join(str(m[k]) for k in fields if m.get(k)) or "출처 미상"


def identifiers(m):
    parts = []
    if m.get("document_id"):
        parts.append(f"문서 {m['document_id']}")
    if m.get("tsu_id") and m["tsu_id"] != m.get("document_id"):
        parts.append(f"TSU {m['tsu_id']}")
    if m.get("citation_id"):
        parts.append(f"인용 {m['citation_id']}")
    return " · ".join(parts) or "식별자 미상"


def build_packet(materials, notes, outline, question, comparison):
    lines = ["# 설교 연구 자료", "## 연구 질문", question or "미작성",
             "발췌는 검색 미리보기입니다. 직접 인용 전 해당 판본과 쪽수를 확인하세요."]
    for i, m in enumerate(materials, 1):
        excerpt = str(m.get("excerpt") or "발췌 없음").replace("\n", "\n> ")
        lines.extend([f"## 자료 {i}", source_line(m), identifiers(m), "> " + excerpt,
                      "### 개인 메모", notes.get(m["tsu_id"]) or "미작성"])
    lines.extend(["## 비교 메모", comparison or "미작성", "## 개요 초안",
                  "\n".join(outline) or "미작성"])
    return "\n\n".join(lines) + "\n"


def locate(text, excerpt):
    text = " ".join(text.split())
    excerpt = " ".join(excerpt.split())
    start = text.find(excerpt)
    if not excerpt or start < 0:
        return ""
    return text[max(0, start - 250):start + len(excerpt) + 250]


def render_evidence(state):
    with st.expander("근거 비교 및 연구 자료 저장"):
        question = st.text_input("연구 질문", value=state.get("question", ""),
                                 key="sermon_evidence_question",
                                 placeholder="바울은 왜 행위와 선한 일을 구분하는가?")
        state["question"] = question
        comparison = st.text_area("비교 메모", value=state.get("comparison", ""),
                                  key="sermon_evidence_comparison",
                                  placeholder="공통점, 해석이 갈리는 이유, 더 확인할 근거")
        state["comparison"] = comparison
        query = st.text_input("담은 자료에서 찾기", placeholder="저자·서명·본문·발췌에서 모든 단어 검색")
        materials = state["materials"]
        rows = filter_materials(materials, query)
        st.caption(f"전체 {len(materials)}건 중 {len(rows)}건 · 필터는 비교와 다운로드에만 적용됩니다.")
        if not rows:
            st.info("검색어를 줄이거나 지워 보세요.")
            return
        selected = st.multiselect("비교할 자료 선택 (비워두면 검색된 자료 전체)",
                                  [m["tsu_id"] for m in rows],
                                  format_func={m["tsu_id"]: f"{i}. {source_line(m)}"
                                               for i, m in enumerate(rows, 1)}.get)
        if selected:
            rows = [m for m in rows if m["tsu_id"] in selected]
        st.caption("검색 발췌는 일부만 표시됩니다. 인용 전 원문과 쪽수를 확인하세요.")
        for i, m in enumerate(rows):
            if i % 2 == 0:
                columns = st.columns(2)
            with columns[i % 2]:
                st.text(f"{i+1}. {source_line(m)}")
                st.text(identifiers(m))
                st.text(m.get("excerpt") or "발췌 없음")
                note = state["notes"].get(m["tsu_id"])
                if note:
                    st.text("개인 메모 · " + note)
                if st.button("추출 원문 대조", key="compare_" + m["tsu_id"]):
                    detail = get_document_detail(m.get("source_label") or "",
                                                 m.get("document_id") or "", [])
                    passage = locate(detail.full_text or "", m.get("excerpt") or "")
                    if detail.error or not passage:
                        st.warning(detail.error or "추출 원문에서 일치하는 발췌를 찾지 못했습니다.")
                    else:
                        st.caption("공백을 정리한 첫 일치 지점과 앞뒤 문맥")
                        st.text(passage)
        st.caption("선택한 발췌와 개인 메모, 연구 질문, 비교 메모, 전체 개요가 포함됩니다.")
        st.download_button("연구 자료 저장 (.md)",
                           build_packet(rows, state["notes"], state["outline_draft"], question, comparison),
                           file_name="sermon-research.md", mime="text/markdown", on_click="ignore")
