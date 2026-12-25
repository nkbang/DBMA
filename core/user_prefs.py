"""core/user_prefs.py — 로컬 사용자 선호 설정 영속화.

두 가지 저장 위치:

1. 서버 프로세스 메모리(`_prefs`) — "온보딩 완료" 기본 플래그.
   Streamlit의 st.session_state는 브라우저 새로고침마다 새 세션으로
   초기화된다. 온보딩 완료 여부처럼 "한 번만 보여주면 되는" 선택을
   session_state에만 저장하면, 브라우저를 새로고침할 때마다 온보딩이
   되살아나 "연구 시작하기" 등을 눌러도 무용지물처럼 보인다. 프로세스
   메모리에 올리면 같은 서버가 떠 있는 동안 새로고침을 버틴다.
   서버 프로세스를 재시작하면(= 앱을 새로 연다) 이 플래그는 초기화되어
   온보딩이 다시 뜬다 — 기본 동작이며, "다시 보지 않기"를 원하면
   온보딩 화면의 체크박스로 아래 2번 파일 기록으로 승격한다.

2. 파일(`.dbma/user_prefs.json`, .gitignore 대상) — 사용자가 명시적으로
   기억해달라고 한 선택:
   - gen_model / temperature: 사이드바 "설정"의 생성 모델·창의성 선택
     (앱 재시작 후에도 유지 — 이전에는 매 재시작마다 기본값으로
     되돌아가 재선택이 필요했다)
   - onboarding_dismissed_permanent: 온보딩 "다음부터 다시 표시하지
     않기" 체크박스
"""

import json
from pathlib import Path

_prefs: dict = {}

_PREFS_FILE = Path(__file__).resolve().parent.parent / ".dbma" / "user_prefs.json"


def _load_file_prefs() -> dict:
    try:
        data = json.loads(_PREFS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save_file_prefs(data: dict) -> None:
    try:
        _PREFS_FILE.parent.mkdir(parents=True, exist_ok=True)
        _PREFS_FILE.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    except OSError:
        # 선호 기록 실패가 앱을 블로킹하면 안 된다(읽기 전용 FS 등).
        pass


def has_dismissed_onboarding() -> bool:
    return bool(_prefs.get("onboarding_dismissed", False)) or bool(
        _load_file_prefs().get("onboarding_dismissed_permanent", False)
    )


def dismiss_onboarding() -> None:
    _prefs["onboarding_dismissed"] = True


def persist_dismiss_onboarding() -> None:
    """온보딩 완료 선택을 파일에 영구 기록한다(서버 재시작後も 유지).

    온보딩 화면의 "다음부터 다시 표시하지 않기" 체크박스만 참일 때
    호출한다 — 체크하지 않으면 기본 동작(재시작 시 재표시)이 유지된다.
    """
    data = _load_file_prefs()
    data["onboarding_dismissed_permanent"] = True
    _save_file_prefs(data)


def get_setting(key: str, default=None):
    """영속 설정을 읽는다. 파일이 없거나 손상되면 default를 반환한다."""
    return _load_file_prefs().get(key, default)


def set_setting(key: str, value) -> None:
    """영속 설정을 기록한다(기존 키는 보존, 해당 키만 갱신)."""
    data = _load_file_prefs()
    data[key] = value
    _save_file_prefs(data)
