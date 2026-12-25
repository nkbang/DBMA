#!/bin/bash
# DBMA 원클릭 Launcher — Finder에서 이중클릭하면 이 파일이 실행됩니다.
#   (인자 없음)  상태 보고 → 기동(미실행 시) → 브라우저 열기
#   (인자 있음)  전체 인자를 핵심 스크립트에 전달, 종료 코드 보존 (예: status / logs 3)
cd "$(dirname "$0")/.." || exit 1

_notify() { # $1=메시지 (공백·큰따옴표·한글 포함 가능)
  osascript - "$1" <<'APPLESCRIPT' || printf '%s\n' "알림을 표시하지 못했습니다." >&2
on run argv
  display notification (item 1 of argv) with title "DBMA Launcher" sound name "Basso"
end run
APPLESCRIPT
}

if [ $# -eq 0 ]; then
  out=$(bash scripts/dbma_launcher.sh status; echo "__EXIT__=$?")
  launch_out=$(bash scripts/dbma_launcher.sh start)
  launch_rc=$?
  printf '%s\n\n%s\n' "$out" "$launch_out" | grep -v '^__EXIT__='
  if [ "$launch_rc" -ne 0 ]; then
    _notify "DBMA 기동 실패 — 터미널 출력을 확인하세요 (종료 코드: $launch_rc)"
    [ -t 0 ] && read -r -p "(실패: 종료 코드 $launch_rc — 창을 닫으려면 Enter) " _ > /dev/null
    exit "$launch_rc"
  fi
  [ -t 0 ] && read -r -p "(Enter를 누르면 이 창이 닫힙니다) " _ > /dev/null
  exit 0
else
  bash scripts/dbma_launcher.sh "$@"
  rc=$?
  if [ "$rc" -ne 0 ]; then
    _notify "DBMA 명령 실패: $* (종료 코드: $rc)"
    [ -t 0 ] && read -r -p "(실패: 종료 코드 $rc — 창을 닫으려면 Enter) " _ > /dev/null
  else
    [ -t 0 ] && read -r -p "(Enter를 누르면 이 창이 닫힙니다) " _ > /dev/null
  fi
  exit "$rc"
fi
