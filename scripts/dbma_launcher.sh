#!/usr/bin/env bash
# scripts/dbma_launcher.sh — 내서재(NAE/DBMA) 원클릭 Launcher (Sprint 02 최종 시정본)
#
#   dbma_launcher.sh [start|stop|restart|status|logs [N]|help]
#
# 설계 원칙 (시정 명령 4개 항목 반영):
#  - Task 1: 상태 파일(pid/starttime/root) 3개 필수값. 실제 포트 리스너·시작시각·
#    작업 디렉터리 모두 확인한 PID(OWNED_PID)에만 SIGTERM. 상태 파일 재읽기로
#    신호 대상 변경 금지. SIGKILL 직전 동일 프로세스 재확인(실패 시 전송 금지).
#  - Task 2: 살아 있는 소유자의 잠금은 경과 시간으로 절대 탈취하지 않음(소유자
#    소멸 시에만 제거). restart는 단일 잠금으로 종료→재기동→준비확인까지 유지.
#  - Task 3: 기존 화면 열기 전 리스너의 dbma_ui.py 진입점+프로젝트 경로 확인.
#    새 기동은 직접 실행한 PID만 관리한다.
#  - Task 4(래퍼): .command 인자 패스스루, open 실패 사용자에게 표시, 성공 로그
#   는 실제 성공 시에만.
#  - Ollama/Docker 컨테이너의 기동·중단 금지 (health 조회만).
#
# 종료 코드: 0 성공 · 1 기동 실패(헬스 미응답/비-DBMA 점유) · 2 소유권 거부 ·
#            3 전제 조건 실패 · 4 잠금 대기 초과
#
# 환경변수(옵션):
#   DBMA_ROOT        기본 /Users/David/DBMA
#   DBMA_ENV         기본 $HOME/envs/dbma311 (공식 운영 venv 고정 — 감사 R7)
#   DBMA_PORT        기본 8501
#   DBMA_HOST        기본 127.0.0.1 (LAN 노출 차단 — 감사 R2)
#   DBMA_NO_BROWSER=1  브라우저 자동 실행 금지

set -u

# F01: 스크립트 위치를 기준으로 프로젝트 root 자동 결정 (override 허용)
if [ -z "${DBMA_ROOT:-}" ]; then
  _SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
  DBMA_ROOT="$_SCRIPT_DIR"
fi
DBMA_ROOT="$(cd "$DBMA_ROOT" 2>/dev/null && pwd || echo "$DBMA_ROOT")"
[ -d "$DBMA_ROOT" ] || die "DBMA_ROOT='$DBMA_ROOT' — 디렉터리 없음" 3
[ -f "$DBMA_ROOT/config.yaml" ] || die "DBMA_ROOT='$DBMA_ROOT'에 config.yaml 없음" 3
DBMA_ENV="${DBMA_ENV:-$HOME/envs/dbma311}"
DBMA_PORT="${DBMA_PORT:-8501}"
DBMA_HOST="${DBMA_HOST:-127.0.0.1}"

LOG_DIR="$DBMA_ROOT/logs"
LAUNCHER_LOG="$LOG_DIR/launcher.log"
SL_DIR="$LOG_DIR/streamlit"
STDOUT_LOG="$SL_DIR/stdout.log"
STATE_FILE="$SL_DIR/${DBMA_PORT}.json"
LOCK_DIR="$SL_DIR/${DBMA_PORT}.lock"

mkdir -p "$LOG_DIR" "$SL_DIR" 2>/dev/null || true

OWNED_PID=""   # Task 1: 소유권 3중 검증이 통과한 PID만 여기에 저장

log() { # log LEVEL MSG
  local line
  line="$(date '+%Y-%m-%dT%H:%M:%S%z') [${DBMA_PORT}] [$1] $2"
  echo "$line"
  echo "$line" >> "$LAUNCHER_LOG" 2>/dev/null || true
}

die() { log "ERROR" "$1"; exit "${2:-1}"; }

# ── 포트 실제 리스너 조회 (lsof 기준) ─────────────────────────────
listener_pid() { # 포트 리스너 PID (없으면 빈 문자열)
  local out
  out=$(lsof -nP -iTCP:"${DBMA_PORT}" -sTCP:LISTEN -t 2>/dev/null | head -1)
  echo "${out:-}"
}

listener_cwd_for() { # $1=PID → 해당 프로세스의 현재 작업 디렉터리 (조회 실패 시 빈 문자열)
  [ -n "${1:-}" ] || return 0
  lsof -a -p "$1" -d cwd -Fn 2>/dev/null | sed -n 's/^n//p' | head -1
}

listener_cwd() { listener_cwd_for "$(listener_pid)"; }

proc_starttime() { # $1=PID → 프로세스 시작 시각 (ps lstart, 로케일 고정)
  LC_ALL=C ps -o lstart= -p "$1" 2>/dev/null | sed 's/^ *//;s/ *$//'
}

proc_cmdline() { # $1=PID → 명령줄
  LC_ALL=C ps -o command= -p "$1" 2>/dev/null
}

port_alive() {
  curl -fs -m 3 "http://127.0.0.1:${DBMA_PORT}/_stcore/health" 2>/dev/null | grep -q "ok"
}

ollama_status() {
  curl -fs -m 3 "http://127.0.0.1:11434/api/version" 2>/dev/null || echo "DOWN"
}

rotate_log() { # 10MB × 5 보존 (BSD stat)
  local f="$1" size i
  [ -f "$f" ] || return 0
  size=$(stat -f %z "$f" 2>/dev/null || echo 0)
  [ "$size" -ge 10485760 ] || return 0
  for i in 4 3 2 1; do
    [ -f "$f.$i" ] && mv "$f.$i" "$f.$((i+1))"
  done
  mv "$f" "$f.1"
}

# ── Task 3: DBMA 신원 확인 (기존 화면 열기 전) ────────────────────
# 리스너의 진입점(dbma_ui.py) + 프로젝트 경로(cwd == DBMA_ROOT) 모두 확인.
listener_is_dbma() {
  local p cmd cwd
  p=$(listener_pid)
  [ -n "$p" ] || return 1
  cmd=$(proc_cmdline "$p")
  case "$cmd" in *dbma_ui.py*) ;; *) return 1 ;; esac
  cwd=$(listener_cwd)
  [ -n "$cwd" ] && [ "$cwd" = "$DBMA_ROOT" ] || return 1
  return 0
}

# ── Task 1: 종료 대상 소유권 3중 확인 (필수값 처리) ────────────────
ownership_ok() {
  OWNED_PID=""
  [ -f "$STATE_FILE" ] || { log "REJECT" "상태 파일 없음 ($STATE_FILE) — 이 서버는 Launcher가 기동한 것이 아님, 신호 금지"; return 1; }
  local pid st rt rec
  rec=$(python3 -c "
import json,sys
d=json.load(open(sys.argv[1]))
print('%s|%s|%s' % (d.get('pid',''), d.get('starttime',''), d.get('root','')))
" "$STATE_FILE" 2>/dev/null)
  [ -n "$rec" ] || { log "REJECT" "상태 파일 파싱 실패 — 신호 금지"; return 1; }
  IFS='|' read -r pid st rt <<< "$rec"
  [ -n "$pid" ] || { log "REJECT" "상태 파일 PID 누락 — 신호 금지"; return 1; }
  # F02: PID가 유효한 양의 정수인지 검사
  case "$pid" in *[!0-9]*|'') log "REJECT" "상태 파일 PID='$pid' — 유효한 양의 정수 아님, 신호 금지"; return 1 ;; esac
  [ -n "$st" ]  || { log "REJECT" "상태 파일 시작 시각 누락 — 신호 금지"; return 1; }
  [ -n "$rt" ]  || { log "REJECT" "상태 파일 프로젝트 경로 누락 — 신호 금지"; return 1; }
  local lt lt_cwd now_st
  lt=$(listener_pid)
  [ -n "$lt" ] || { log "REJECT" "포트 ${DBMA_PORT} 리스너 없음 — 신호 금지"; return 1; }
  [ "$lt" = "$pid" ] || { log "REJECT" "대조 실패: 기록 PID=$pid ≠ 포트 ${DBMA_PORT} 실제 리스너 PID=$lt — 신호 금지"; return 1; }
  kill -0 "$pid" 2>/dev/null || { log "REJECT" "기록 PID=$pid 프로세스 소멸 — 신호 금지"; return 1; }
  now_st=$(proc_starttime "$pid")
  [ -n "$now_st" ] || { log "REJECT" "시작 시각 조회 실패 (ps) — 신호 금지"; return 1; }
  [ "$now_st" = "$st" ] || { log "REJECT" "대조 실패: 시작시각 (기록='$st' 실제='$now_st') — PID 재사용 의심, 신호 금지"; return 1; }
  lt_cwd=$(listener_cwd)
  [ -n "$lt_cwd" ] || { log "REJECT" "작업 디렉터리 조회 실패 (lsof cwd) — 신호 금지"; return 1; }
  [ "$lt_cwd" = "$rt" ] || { log "REJECT" "대조 실패: 프로젝트 경로 (기록='$rt' 실제 cwd='$lt_cwd') — 신호 금지"; return 1; }
  # F02: 현재 DBMA_ROOT와 리스너 cwd 일치 확인
  [ "$lt_cwd" = "$DBMA_ROOT" ] || { log "REJECT" "대조 실패: 현재 DBMA_ROOT='$DBMA_ROOT' ≠ 리스너 cwd='$lt_cwd' — 신호 금지"; return 1; }
  OWNED_PID="$pid"
  # F03: 최초 승인 신원 고정 (상태 파일 재조회로 대체 금지)
  _APPROVED_PID="$pid"
  _APPROVED_ST="$now_st"
  _APPROVED_RT="$rt"
  log "INFO" "소유권 확인: PID=$pid starttime='$now_st' cwd='$lt_cwd'"
  return 0
}

# ── Task 1: SIGKILL 직전 동일 프로세스 재확인 ──────────────────────
kill_identity_check() { # $1=PID → "OK" 또는 실패 사유
  local p="$1" lt st
  lt=$(listener_pid)
  [ -n "$lt" ] || { echo "리스너가 이미 소멸"; return 0; }
  [ "$lt" = "$p" ] || { echo "리스너 PID 변경: $p → $lt"; return 0; }
  kill -0 "$p" 2>/dev/null || { echo "프로세스 소멸"; return 0; }
  st=$(proc_starttime "$p")
  [ -n "$st" ] || { echo "시작시각 조회 실패"; return 0; }
  # F03: 고정된 최초 승인 신원과 대조 (상태 파일 재조회 금지)
  [ "$p" = "$_APPROVED_PID" ] || { echo "PID 불일치 (승인='$_APPROVED_PID' 실제='$p')"; return 0; }
  [ "$st" = "$_APPROVED_ST" ] || { echo "시작시각 불일치 (승인='$_APPROVED_ST' 실제='$st')"; return 0; }
  echo "OK"
  return 0
}

# ── Task 2: 포트별 직렬화 잠금 (살아 있는 소유자 절대 탈취하지 않음) ─
port_lock() {
  local i owner
  for i in $(seq 1 60); do
    if mkdir "$LOCK_DIR" 2>/dev/null; then
      echo "$$" > "$LOCK_DIR/owner" 2>/dev/null
      return 0
    fi
    owner=$(cat "$LOCK_DIR/owner" 2>/dev/null)
    # 스텔스 잠금은 소유 프로세스 소멸 시에만 제거 (경과 시간으로 삭제 금지)
    if [ -n "$owner" ] && ! kill -0 "$owner" 2>/dev/null; then
      log "WARN" "잠금 소유자 $owner 소멸 — 스텔스 잠금 제거"
      rm -rf "$LOCK_DIR" 2>/dev/null
      continue
    fi
    sleep 1
  done
  die "잠금 대기 초과 (60s) — 포트 ${DBMA_PORT}의 다른 Launcher 작업 진행 중 (소유자 생존, 탈취하지 않음)" 4
}

port_unlock() {
  local owner
  owner=$(cat "$LOCK_DIR/owner" 2>/dev/null)
  [ "$owner" = "$$" ] && rm -rf "$LOCK_DIR" 2>/dev/null
}

write_state() { # write_state PID STARTTIME
  printf '{\n  "pid": %s,\n  "port": %s,\n  "starttime": "%s",\n  "root": "%s",\n  "launched_at": "%s",\n  "launched_epoch": %s\n}\n' \
    "$1" "$DBMA_PORT" "$2" "$DBMA_ROOT" "$(date '+%Y-%m-%dT%H:%M:%S%z')" "$(date +%s)" > "$STATE_FILE"
}

maybe_open_browser() { # Task 4: open 실패는 표시, 성공 로그는 실제 성공 시에만
  [ "${DBMA_NO_BROWSER:-0}" = "1" ] && return 0
  local url
  url="http://$DBMA_HOST:$DBMA_PORT"
  if open "$url" 2>/dev/null; then
    log "INFO" "브라우저 실행 ($url)"
  else
    log "WARN" "브라우저 실패: open 호출 실패 ($url) — 서버는 계속 실행 중, 수동으로 URL을 열어 주세요"
  fi
  return 0
}

# ── start 코어 (잠금 취득 후 호출; Task 2/3) ─────────────────────
_start_core() {
  local lpid
  lpid=$(listener_pid)
  if [ -n "$lpid" ]; then
    if listener_is_dbma; then
      if port_alive; then
        log "OK" "기존 DBMA 감지 (PID $lpid) — 기존 PID 유지, 화면 재개기 (종료 권한 미인수)"
        maybe_open_browser
        return 0
      fi
      log "ERROR" "DBMA 리스너(PID $lpid)가 있으나 헬스 미응답 — 상태 불명, 개입 불가"
      return 1
    fi
    log "ERROR" "포트 ${DBMA_PORT}를 비-DBMA 프로세스가 점유 (PID $lpid: $(proc_cmdline "$lpid" | cut -c1-60)) — 화면 미개기, 관리 상태 미기록"
    return 1
  fi

  rotate_log "$STDOUT_LOG"
  local newpid startt tmp
  tmp="$SL_DIR/${DBMA_PORT}.pidtmp"
  (
    cd "$DBMA_ROOT" || exit 1
    nohup "$DBMA_ENV/bin/streamlit" run dbma_ui.py \
      --server.headless true \
      --server.address "$DBMA_HOST" \
      --server.port "$DBMA_PORT" \
      >> "$STDOUT_LOG" 2>&1 &
    echo $! > "$tmp"
    disown
  )
  newpid=$(cat "$tmp" 2>/dev/null); newpid="${newpid:-}"
  rm -f "$tmp"
  [ -n "$newpid" ] || { log "ERROR" "백그라운드 기동 실패"; return 1; }
  startt=$(proc_starttime "$newpid")
  write_state "$newpid" "$startt"
  log "INFO" "기동 시작 (PID $newpid, ${DBMA_HOST}:${DBMA_PORT}, env=$DBMA_ENV)"

  local i up=0 actpid
  for i in $(seq 1 30); do
    if port_alive; then up=1; break; fi
    actpid=$(listener_pid)
    # 본 프로세스 소멸 + 타 프로세스가 포트 보유 + 헬스도 미응답 → 조기 실패
    if [ -n "$actpid" ] && [ "$actpid" != "$newpid" ] && ! kill -0 "$newpid" 2>/dev/null; then break; fi
    sleep 1
  done
  if [ "$up" = "1" ]; then
    actpid=$(listener_pid)
    if [ "$actpid" = "$newpid" ]; then
      : # 예상된 경우
    elif [ -n "$actpid" ]; then
      rm -f "$STATE_FILE"
      log "ERROR" "헬스 ok이나 포트 ${DBMA_PORT}가 증명되지 않은 PID(${actpid:-없음})가 점유 — 관리 상태 미기록, 기동 실패로 처리"
      return 1
    else
      # F04: 헬스 ok이지만 리스너 PID 조회 실패 → 실패 처리
      rm -f "$STATE_FILE"
      log "ERROR" "헬스 ok이나 리스너 PID 조회 실패 — 관리 상태 미기록, 기동 실패로 처리"
      return 1
    fi
    log "OK" "서버 응답 확인 (http://$DBMA_HOST:$DBMA_PORT)"
    maybe_open_browser
    return 0
  fi
  rm -f "$STATE_FILE"
  log "ERROR" "30초 내 응답 없음 — stdout 로그 최미: $(tail -n 5 "$STDOUT_LOG" 2>/dev/null | tr '\n' '|')"
  return 1
}

# ── stop 코어 (잠금 취득 후 호출; Task 1) ────────────────────────
_stop_core() {
  local lpid
  lpid=$(listener_pid)
  if [ -z "$lpid" ]; then
    rm -f "$STATE_FILE"
    log "OK" "포트 ${DBMA_PORT}에 종료할 인스턴스 없음"
    return 0
  fi
  if ! ownership_ok; then
    log "FAIL" "stop 거부: 포트 ${DBMA_PORT} 리스너(PID $lpid)는 Launcher 소유가 아님 — 어떤 신호도 전송하지 않음"
    return 2
  fi
  local pid="$OWNED_PID" v i
  log "INFO" "SIGTERM → PID: $pid (포트 ${DBMA_PORT}, 3중 검증 통과)"
  kill "$pid" 2>/dev/null || true
  for i in 1 2 3 4 5; do
    kill -0 "$pid" 2>/dev/null || { log "OK" "종료 완료 (PID $pid)"; break; }
    sleep 1
  done
  if kill -0 "$pid" 2>/dev/null; then
    v=$(kill_identity_check "$pid")
    if [ "$v" != "OK" ]; then
      log "FAIL" "강제 종료 직전 신원 확인 실패 ($v) — SIGKILL 미전송, 중단"
      return 2
    fi
    log "WARN" "5초 내 미종료 — 신원 재확인 통과, SIGKILL: $pid"
    kill -9 "$pid" 2>/dev/null || true
    sleep 1
  fi
  rm -f "$STATE_FILE"
  if [ -z "$(listener_pid)" ]; then
    log "OK" "종료 완료 — 포트 ${DBMA_PORT} 해제"
    return 0
  fi
  log "FAIL" "신호 전송했으나 포트 ${DBMA_PORT}가 여전히 사용 중"
  return 2
}

# ── 명령 래퍼 (Task 2: restart는 단일 잠금 유지) ──────────────────
cmd_start() {
  [ -x "$DBMA_ENV/bin/streamlit" ] || die "venv($DBMA_ENV)/bin/streamlit 없음 — DBMA_ENV 확인" 3
  [ -f "$DBMA_ROOT/config.yaml" ] || die "프로젝트 root($DBMA_ROOT)에 config.yaml 없음" 3
  local os
  os=$(ollama_status)
  case "$os" in
    *version*) : ;;
    *) log "WARN" "Ollama 무응답 — degraded 기동 (Ollama 의존 기능 경고 출력)" ;;
  esac
  port_lock
  trap 'port_unlock' EXIT
  _start_core
  local rc=$?
  port_unlock; trap - EXIT
  exit "$rc"
}

cmd_stop() {
  port_lock
  trap 'port_unlock' EXIT
  _stop_core
  local rc=$?
  port_unlock; trap - EXIT
  exit "$rc"
}

cmd_restart() {
  # F05: stop 이전에 기동 전제 조건을 먼저 검증 — 실패 시 기존 서버 종료 금지
  [ -x "$DBMA_ENV/bin/streamlit" ] || die "venv($DBMA_ENV)/bin/streamlit 없음 — DBMA_ENV 확인" 3
  [ -f "$DBMA_ROOT/config.yaml" ] || die "프로젝트 root($DBMA_ROOT)에 config.yaml 없음" 3
  command -v curl >/dev/null 2>&1 || die "curl 명령 없음" 3
  command -v lsof >/dev/null 2>&1 || die "lsof 명령 없음" 3

  port_lock
  trap 'port_unlock' EXIT
  _stop_core
  local rc=$?
  if [ "$rc" -ne 0 ]; then
    log "FAIL" "restart 중단: stop 단계 실패 (코드 $rc) — 재기동하지 않음"
    port_unlock; trap - EXIT
    exit "$rc"
  fi
  _start_core
  rc=$?
  port_unlock; trap - EXIT
  exit "$rc"
}

# ── status ────────────────────────────────────────────────────────
cmd_status() {
  echo "== 내서재(NAE) 상태 — $(date '+%Y-%m-%d %H:%M:%S') =="
  local lpid
  lpid=$(listener_pid)
  if port_alive; then
    if listener_is_dbma; then
      if [ -f "$STATE_FILE" ]; then
        echo "UI ($DBMA_HOST:$DBMA_PORT)    : 실행 중 — Launcher 관리 (리스너 PID: $lpid)"
      else
        echo "UI ($DBMA_HOST:$DBMA_PORT)    : 실행 중 — Launcher 비관리 (리스너 PID: $lpid, stop 불가)"
      fi
    else
      echo "UI ($DBMA_HOST:$DBMA_PORT)    : 비-DBMA 프로세스가 포트 점유 (PID: $lpid)"
    fi
  elif [ -n "$lpid" ]; then
    echo "UI ($DBMA_HOST:$DBMA_PORT)    : 리스너 있으나 헬스 미응답 (PID: $lpid)"
  else
    echo "UI ($DBMA_HOST:$DBMA_PORT)    : 미실행"
  fi
  echo "Ollama (11434)        : $(ollama_status)"
  if command -v docker >/dev/null 2>&1; then
    local nq dq
    nq=$(docker ps --filter name=nae_qdrant --format '{{.Status}}' 2>/dev/null | head -1)
    echo "nae_qdrant (7333)     : ${nq:-미실행}"
    if curl -fs -m 2 http://127.0.0.1:6333/ >/dev/null 2>&1; then dq="실행 중"; else dq="미실행 (선택 — legacy)"; fi
    echo "dbma_qdrant (6333)    : $dq"
  else
    echo "docker                : 미설치/미실행"
  fi
  # 8799: HTTP 무응답과 LaunchAgent 미로드를 구별
  local md_la
  if [ -f "$HOME/Library/LaunchAgents/com.dbma.nae.dashboard.plist" ]; then
    if launchctl print "gui/$(id -u)/com.dbma.nae.dashboard" >/dev/null 2>&1; then
      md_la=" 로드됨"
    else
      md_la=" 미로드 (plist 존재)"
    fi
  else
    md_la=" 미로드 (plist 없음)"
  fi
  if curl -fs -m 2 http://127.0.0.1:8799/ >/dev/null 2>&1; then
    echo "모니터 대시보드 (8799): 실행 중 (LaunchAgent:$md_la)"
  else
    echo "모니터 대시보드 (8799): HTTP 무응답 (LaunchAgent:$md_la)"
  fi
  echo "로그: $LAUNCHER_LOG / $STDOUT_LOG / $LOG_DIR/dbma_ui.log"
}

# ── logs ──────────────────────────────────────────────────────────
cmd_logs() {
  local n="${1:-50}"
  echo "── launcher.log (최미 ${n}행) ──"
  tail -n "$n" "$LAUNCHER_LOG" 2>/dev/null || echo "(없음)"
  echo
  echo "── streamlit stdout (최미 ${n}행) ──"
  tail -n "$n" "$STDOUT_LOG" 2>/dev/null || echo "(없음)"
  echo
  echo "── app (dbma_ui.log, 최미 ${n}행) ──"
  tail -n "$n" "$LOG_DIR/dbma_ui.log" 2>/dev/null || echo "(없음)"
}

usage() {
  cat <<'USAGE'
사용법: dbma_launcher.sh [start|stop|restart|status|logs [N]|help]

  start      Streamlit UI 기동 (127.0.0.1:8501, venv: ~/envs/dbma311)
             이미 실행 중인 정상 DBMA라면 유지 + 브라우저만 열기 (종료 권한 미인수)
  stop       Launcher가 기동한 인스턴스 종료 (소유권 3중 대조 실패 시 거부, 코드 2)
  restart    stop → start (단일 잠금 유지, stop 거부 시 즉시 중단)
  status     UI / Ollama / Qdrant / 대시보드 상태 조회 (쓰기 없음)
  logs [N]   launcher · streamlit stdout · app 로그 최미 N행 (기본 50)

종료 코드: 0 성공 · 1 기동 실패 · 2 소유권 거부 · 3 전제 실패 · 4 잠금 초과

환경변수: DBMA_ROOT / DBMA_ENV / DBMA_PORT / DBMA_HOST / DBMA_NO_BROWSER=1
USAGE
}

case "${1:-help}" in
  start)    cmd_start ;;
  stop)     cmd_stop ;;
  restart)  cmd_restart ;;
  status)   cmd_status ;;
  logs)     shift; cmd_logs "${1:-50}" ;;
  help|-h|--help) usage ;;
  *) usage; exit 1 ;;
esac
