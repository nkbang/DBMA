"""tests/test_onboarding_topnav.py - 랜딩 화면 상단 네비게이션 버튼 회귀 테스트.

원래 정적 <a href="#">/<button>로만 있어 클릭해도 아무 화면 전환이
일어나지 않던 버그를 실제 st.button + nav_page 전환으로 고친 뒤 추가함.
"""

import os

import pytest
from streamlit.testing.v1 import AppTest

import core.user_prefs

APP_PATH = os.path.join(os.path.dirname(__file__), "..", "ui", "app.py")


@pytest.fixture(autouse=True)
def _isolate_user_prefs(monkeypatch, tmp_path):
    """dismiss_onboarding()은 프로세스 메모리(core.user_prefs._prefs)에
    남는다 — 테스트끼리 그 상태를 공유하지 않도록 매 테스트마다 새
    dict로 초기화한다. 파일 기반 기록(.dbma/user_prefs.json)도
    tmp_path로 바꿔 실제 사용자 선택이 테스트에 영향을 주지 않게
    한다."""
    monkeypatch.setattr(core.user_prefs, "_prefs", {})
    monkeypatch.setattr(core.user_prefs, "_PREFS_FILE", tmp_path / "user_prefs.json")


def _run_onboarding() -> AppTest:
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    at.session_state["show_onboarding"] = True
    at.run()
    return at


def test_topnav_library_button_navigates_to_library():
    at = _run_onboarding()
    at.button(key="topnav_library").click().run()
    assert not at.exception
    assert at.session_state["show_onboarding"] is False
    assert at.session_state["nav_page"] == "Library"


def test_topnav_research_button_navigates_to_research():
    at = _run_onboarding()
    at.button(key="topnav_research").click().run()
    assert not at.exception
    assert at.session_state["nav_page"] == "Research"


def test_topnav_explore_button_navigates_to_ai_chat():
    at = _run_onboarding()
    at.button(key="topnav_explore").click().run()
    assert not at.exception
    # [NAE Phase 1 화면 통합] "AI에게 질문"은 Research(연구·채팅) 화면의
    # "채팅" 뷰로 통합됨.
    assert at.session_state["nav_page"] == "Research"
    assert at.session_state["research_workspace_view"] == "채팅"


def test_topnav_login_button_is_disabled():
    at = _run_onboarding()
    assert at.button(key="topnav_login").disabled is True


def test_footer_help_button_navigates_to_help():
    at = _run_onboarding()
    at.button(key="footer_help").click().run()
    assert not at.exception
    assert at.session_state["show_onboarding"] is False
    assert at.session_state["nav_page"] == "도움말"
