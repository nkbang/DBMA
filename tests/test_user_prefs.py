"""tests/test_user_prefs.py - 온보딩 완료 여부·영속 설정 회귀 테스트.

"연구 시작하기" 등 온보딩 종료 버튼이 session_state만 바꾸면, 브라우저를
새로고침할 때마다 온보딩이 되살아나던 버그의 회귀 방지 테스트. 프로세스
메모리(모듈 전역 dict)에 남기므로 서버 재시작 시에는 다시 초기화된다 —
그 경계는 프로세스 재시작 자체를 흉내낼 수 없어, "새 프로세스가 파일을
읽어 dismiss로 판단한다"는 파일 경로로 검증한다.
"""

import pytest

import core.user_prefs


@pytest.fixture(autouse=True)
def _isolate_prefs(monkeypatch, tmp_path):
    # 인메모리 플래그: 매 테스트마다 새 dict.
    monkeypatch.setattr(core.user_prefs, "_prefs", {})
    # 파일 기록: tmp_path의 (없는) 경로로 바꿔 실제
    # .dbma/user_prefs.json(사용자의 실제 선택)이 테스트에 영향을
    # 주지 않게 한다.
    monkeypatch.setattr(core.user_prefs, "_PREFS_FILE", tmp_path / "user_prefs.json")


def test_defaults_to_not_dismissed():
    assert core.user_prefs.has_dismissed_onboarding() is False


def test_dismiss_persists_across_calls():
    core.user_prefs.dismiss_onboarding()
    assert core.user_prefs.has_dismissed_onboarding() is True


def test_missing_prefs_file_does_not_raise():
    # 파일이 아예 없는 최초 실행 상태를 시뮬레이션.
    assert core.user_prefs.has_dismissed_onboarding() is False


def test_permanent_dismiss_survives_process_restart():
    # "다음부터 다시 표시하지 않기" 체크박스 경로 — 파일에 기록하면
    # 새 프로세스(인메모리 dict가 비어 있는 상태)에서도 dismiss로
    # 판단한다.
    core.user_prefs.persist_dismiss_onboarding()
    core.user_prefs._prefs = {}  # 새 프로세스 import 시점 시뮬레이션
    assert core.user_prefs.has_dismissed_onboarding() is True


def test_plain_dismiss_does_not_write_permanent_record():
    # 체크박스 미체크(인메모리 dismiss만)이면 파일이 만들어지지 않고,
    # 기본 동작(재시작 시 재표시)이 유지된다.
    core.user_prefs.dismiss_onboarding()
    assert not core.user_prefs._PREFS_FILE.exists()
    core.user_prefs._prefs = {}
    assert core.user_prefs.has_dismissed_onboarding() is False


def test_setting_roundtrip_preserves_other_keys():
    core.user_prefs.set_setting("gen_model", "llama3.1:8b")
    core.user_prefs.set_setting("temperature", 0.4)
    assert core.user_prefs.get_setting("gen_model") == "llama3.1:8b"
    assert core.user_prefs.get_setting("temperature") == 0.4
    # 다른 키를 추가로 써도 기존 키가 보존된다.
    core.user_prefs.persist_dismiss_onboarding()
    assert core.user_prefs.get_setting("gen_model") == "llama3.1:8b"
    assert core.user_prefs.has_dismissed_onboarding() is True


def test_corrupt_prefs_file_falls_back_to_default():
    core.user_prefs._PREFS_FILE.write_text("not-json", encoding="utf-8")
    assert core.user_prefs.get_setting("gen_model", "fallback") == "fallback"
    assert core.user_prefs.has_dismissed_onboarding() is False
