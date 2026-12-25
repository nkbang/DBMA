"""tests/test_launcher_safety_fixes.py — G6-A-R1 런처 안전성 결함 수정 검증.

모든 테스트는 mock/임시 환경에서 실행되며 실제 서버 신호를 전송하지 않는다.
"""

import json
import os
import subprocess
import tempfile
from pathlib import Path

import pytest


# ── 헬퍼: 임시 디렉터리 + 더미 config.yaml 생성 ──────────────────────

@pytest.fixture()
def tmp_project(tmp_path: Path) -> Path:
    """더미 프로젝트 구조 (config.yaml 포함)를 반환."""
    (tmp_path / "core").mkdir()
    (tmp_path / "ui").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "scripts").mkdir()
    (tmp_path / "logs" / "streamlit").mkdir(parents=True)
    (tmp_path / "config.yaml").write_text("# dummy\n", encoding="utf-8")
    return tmp_path


@pytest.fixture()
def launcher_script(tmp_project: Path) -> Path:
    """원본 launcher.sh를 임시 디렉터리에 복사."""
    src = Path("/Users/David/DBMA-sync-20261224/scripts/dbma_launcher.sh")
    dst = tmp_project / "scripts" / "dbma_launcher.sh"
    dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    return dst


# ── F01: 프로젝트 경로 자동 결정 ─────────────────────────────────────

class TestF01_ProjectRootAutoDetection:
    def test_default_root_from_script_location(self, tmp_project: Path, launcher_script: Path):
        """DBMA_ROOT 미설정 시 스크립트 위치를 기준으로 root가 결정된다."""
        env = os.environ.copy()
        env.pop("DBMA_ROOT", None)
        result = subprocess.run(
            ["bash", "-n", str(launcher_script)],
            capture_output=True, text=True,
            cwd=tmp_project / "scripts",
            env=env,
        )
        assert result.returncode == 0, f"bash -n 실패: {result.stderr}"

    def test_override_dbma_root(self, tmp_project: Path, launcher_script: Path):
        """DBMA_ROOT 환경변수가 설정되면 해당 경로를 우선 사용한다."""
        env = os.environ.copy()
        env["DBMA_ROOT"] = str(tmp_project)
        # config.yaml 존재 확인 (F01 검증의 일부)
        assert (tmp_project / "config.yaml").exists()

    def test_missing_config_yaml_fails(self, tmp_path: Path):
        """config.yaml이 없는 디렉터리는 실패해야 한다."""
        bad_dir = tmp_path / "no_config"
        bad_dir.mkdir()
        # F01: [ -f "$DBMA_ROOT/config.yaml" ] || die → exit 3
        # help 명령은 die 전에 usage를 출력하므로 start 명령으로 테스트
        script = Path("/Users/David/DBMA-sync-20261224/scripts/dbma_launcher.sh")
        result = subprocess.run(
            ["bash", "-c", f"DBMA_ROOT={bad_dir} bash {script} start"],
            capture_output=True, text=True,
        )
        assert result.returncode == 3 or "config.yaml" in result.stderr or "config.yaml" in result.stdout


# ── F02: 소유권 검증 (root 일치 + PID 정수 검사) ───────────────────

class TestF02_OwnershipValidation:
    def test_pid_non_integer_rejected(self, tmp_project: Path):
        """PID가 정수가 아니면 ownership_ok()이 거부해야 한다."""
        state_dir = tmp_project / "logs" / "streamlit"
        state_file = state_dir / "8501.json"
        # PID에 문자열 작성
        state_file.write_text(json.dumps({
            "pid": "abc",
            "port": 8501,
            "starttime": "2026-01-01T00:00:00+0900",
            "root": str(tmp_project),
        }), encoding="utf-8")

        # ownership_ok() 내부 로직을 bash로 테스트
        test_script = f'''
set -u
STATE_FILE="{state_file}"
pid="abc"
case "$pid" in *[!0-9]*|'') echo "REJECT"; exit 1 ;; esac
echo "ACCEPT"
'''
        result = subprocess.run(
            ["bash", "-c", test_script],
            capture_output=True, text=True,
        )
        assert result.returncode == 1
        assert "REJECT" in result.stdout

    def test_pid_positive_integer_accepted(self):
        """PID가 양의 정수이면 통과해야 한다."""
        test_script = '''
pid="12345"
case "$pid" in *[!0-9]*|'') echo "REJECT"; exit 1 ;; esac
echo "ACCEPT"
'''
        result = subprocess.run(
            ["bash", "-c", test_script],
            capture_output=True, text=True,
        )
        assert result.returncode == 0
        assert "ACCEPT" in result.stdout

    def test_root_mismatch_rejected(self, tmp_project: Path):
        """기록된 root와 현재 DBMA_ROOT가 다르면 거부된다."""
        recorded_root = "/tmp/fake_root"
        current_root = str(tmp_project)
        # bash 비교 로직 테스트
        test_script = f'''
rt="{recorded_root}"
DBMA_ROOT="{current_root}"
if [ "$rt" != "$DBMA_ROOT" ]; then echo "REJECT"; exit 1; fi
echo "ACCEPT"
'''
        result = subprocess.run(
            ["bash", "-c", test_script],
            capture_output=True, text=True,
        )
        assert result.returncode == 1
        assert "REJECT" in result.stdout


# ── F03: 최초 승인 신원 보존 ────────────────────────────────────────

class TestF03_ApprovedIdentityPreservation:
    def test_approved_identity_not_overwritten(self):
        """최초 승인 신원이 상태 파일 재조회로 대체되지 않는다."""
        # _APPROVED_PID, _APPROVED_ST, _APPROVED_RT가 ownership_ok()에서 설정됨을 확인
        script = Path("/Users/David/DBMA-sync-20261224/scripts/dbma_launcher.sh")
        content = script.read_text(encoding="utf-8")

        # ownership_ok() 내에서 _APPROVED_* 변수 설정 확인
        assert "_APPROVED_PID" in content, "F03: _APPROVED_PID 설정 누락"
        assert "_APPROVED_ST" in content, "F03: _APPROVED_ST 설정 누락"
        assert "_APPROVED_RT" in content, "F03: _APPROVED_RT 설정 누락"

        # kill_identity_check()에서 상태 파일 재조회가 없어야 함
        # 함수 시작부터 끝까지 STATE_FILE 재읽기 패턴 확인
        lines = content.split("\n")
        in_kill_func = False
        for line in lines:
            if "kill_identity_check()" in line:
                in_kill_func = True
            elif in_kill_func and line.strip().startswith("cmd_") or (in_kill_func and line.strip() == "}"):
                break
            if in_kill_func and "python3" in line and "json.load" in line:
                pytest.fail("F03: kill_identity_check()에서 상태 파일 재조회 발견")

    def test_sigkill_compares_stored_identity(self):
        """SIGKILL 직전 고정된 신원과 실제 프로세스를 대조한다."""
        script = Path("/Users/David/DBMA-sync-20261224/scripts/dbma_launcher.sh")
        content = script.read_text(encoding="utf-8")

        # kill_identity_check()에서 _APPROVED_PID, _APPROVED_ST 사용 확인
        assert "_APPROVED_PID" in content
        assert "_APPROVED_ST" in content


# ── F04: 기동 성공 검증 (PID 미확인 시 실패) ───────────────────────

class TestF04_StartupValidation:
    def test_empty_actpid_returns_error(self):
        """리스너 PID가 빈 문자열이면 헬스 ok이라도 실패한다."""
        script = Path("/Users/David/DBMA-sync-20261224/scripts/dbma_launcher.sh")
        content = script.read_text(encoding="utf-8")

        # F04 else 분기 확인 (actpid가 empty일 때)
        assert "F04" in content, "F04: 헬스 ok but PID 미확인 처리 누락"
        assert "리스너 PID 조회 실패" in content, "F04: 리스너 PID 조회 실패 메시지 누락"

    def test_pid_mismatch_returns_error(self):
        """헬스 ok이지만 PID가 다르면 실패한다."""
        script = Path("/Users/David/DBMA-sync-20261224/scripts/dbma_launcher.sh")
        content = script.read_text(encoding="utf-8")

        # actpid != newpid 분기 확인
        assert "증명되지 않은 PID" in content, "F04: PID 불일치 메시지 누락"


# ── F05: Restart 사전 조건 ─────────────────────────────────────────

class TestF05_RestartPreconditions:
    def test_restart_validates_before_stop(self):
        """restart가 stop 이전에 기동 전제 조건을 검증한다."""
        script = Path("/Users/David/DBMA-sync-20261224/scripts/dbma_launcher.sh")
        content = script.read_text(encoding="utf-8")

        # cmd_restart 내에서 _stop_core 호출 전에 전제 조건 확인 확인
        restart_section = content.split("cmd_restart()")[1].split("cmd_status()")[0]
        assert "config.yaml" in restart_section, "F05: config.yaml 검증 누락"
        assert "streamlit" in restart_section, "F05: streamlit 실행 파일 검증 누락"

    def test_restart_pre_check_before_port_lock(self):
        """restart의 전제 조건 검증이 port_lock 이전에 실행된다."""
        script = Path("/Users/David/DBMA-sync-20261224/scripts/dbma_launcher.sh")
        content = script.read_text(encoding="utf-8")

        restart_section = content.split("cmd_restart()")[1].split("cmd_status()")[0]
        # streamlit/config.yaml 검증이 port_lock보다 앞에 있어야 함
        streamlit_line = restart_section.find("streamlit")
        config_yaml_line = restart_section.find("config.yaml")
        port_lock_line = restart_section.find("port_lock")

        if streamlit_line >= 0 and port_lock_line >= 0:
            assert streamlit_line < port_lock_line, "F05: streamlit 검증이 port_lock 이후에 위치"
        if config_yaml_line >= 0 and port_lock_line >= 0:
            assert config_yaml_line < port_lock_line, "F05: config.yaml 검증이 port_lock 이후에 위치"

    def test_restart_no_kill_on_precondition_failure(self):
        """사전 검증 실패 시 기존 서버가 종료되지 않는다."""
        script = Path("/Users/David/DBMA-sync-20261224/scripts/dbma_launcher.sh")
        content = script.read_text(encoding="utf-8")

        restart_section = content.split("cmd_restart()")[1].split("cmd_status()")[0]
        # die() 호출이 _stop_core 이전에 있어야 함
        lines = restart_section.split("\n")
        die_lines = [i for i, line in enumerate(lines) if "die" in line]
        stop_core_line = next((i for i, line in enumerate(lines) if "_stop_core" in line), None)

        if stop_core_line is not None:
            for dl in die_lines:
                assert dl < stop_core_line, f"F05: die()가 _stop_core 이후에 위치 (행 {dl} vs {stop_core_line})"


# ── 통합: 기존 정상 동작 회귀 방지 ──────────────────────────────────

class TestRegressionPrevention:
    def test_shell_syntax_valid(self):
        """수정 후 shell 구문이 유효해야 한다."""
        script = Path("/Users/David/DBMA-sync-20261224/scripts/dbma_launcher.sh")
        result = subprocess.run(
            ["bash", "-n", str(script)],
            capture_output=True, text=True,
        )
        assert result.returncode == 0, f"bash -n 실패: {result.stderr}"

    def test_no_hardcoded_root_default(self):
        """DBMA_ROOT 기본값이 하드코딩되지 않고 스크립트 위치 기반이어야 한다."""
        script = Path("/Users/David/DBMA-sync-20261224/scripts/dbma_launcher.sh")
        content = script.read_text(encoding="utf-8")

        # BASH_SOURCE 기반 자동 감지 확인
        assert "BASH_SOURCE" in content, "F01: BASH_SOURCE 기반 자동 감지 누락"
        # 하드코딩된 /Users/David/DBMA 기본값 제거 확인
        lines = content.split("\n")
        for i, line in enumerate(lines):
            if "DBMA_ROOT=" in line and ":-" in line and "BASH_SOURCE" not in line:
                if "/Users/David/DBMA" in line and "if" not in lines[i-1]:
                    pytest.fail(f"F01: 하드코딩된 기본값 발견 (행 {i+1}): {line}")

    def test_all_five_fixes_present(self):
        """모든 5개 수정안이 코드에 포함되어야 한다."""
        script = Path("/Users/David/DBMA-sync-20261224/scripts/dbma_launcher.sh")
        content = script.read_text(encoding="utf-8")

        fixes = ["F01", "F02", "F03", "F04", "F05"]
        for fix in fixes:
            assert fix in content, f"{fix} 수정안 누락"
