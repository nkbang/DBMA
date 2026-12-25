# 설교 작성 모델 지침 정렬 결과

진행률 100% · ADR-009 및 Amendment A 기준

- 세 Modelfile과 로컬 my-theology-bot-v2·v3·v4의 latest에 동일한 SYSTEM을 적용했다. 1689 신앙고백 전통, 본문 흐름, 은혜와 선행, 회중의 질문, 예화 출처, 강단 문체를 명시했다.
- 기존 모델별 가중치, 템플릿, 생성 옵션을 유지했다. V3 최초 비교는 파라미터 출력 순서 때문에 중단했고 행 정렬 후 세 모델 모두 일치했다. V2와 V3의 실질적인 설정 차이는 사라졌다.
- 로컬 복구는 각 모델에 대해 다음과 같이 실행한다. 예컨대 `ollama cp my-theology-bot-v2:before-sermon-20261225 my-theology-bot-v2:latest`. 적용본 태그는 sermon-20261225다.
- test_theology_sermon_profile, test_sermon_no_fabricated_illustration, test_sermon_draft_repeat_penalty 합계 13건 통과.
- V2 단독 호출에서 엡 2:8–10 요약을 주고 봉사를 쉬는 성도의 두려움을 질문했다. 정상 종료하고 질문에 답했지만 行爲(행위) 혼입과 어색한 표현이 남았다. V3·V4 장문 품질과 UI 전체 경로는 검증하지 않았다. V4 추론 설정도 기존과 같다.

## 후속 중복 정리 완료 (100%)

가중치와 실행 설정이 같은 V3 latest를 DBMA 기본 V2로 통합하고 V3 정의를 제거했다. V2·V3·V4의 sermon-20261225 태그도 제거했다. 위 적용본 태그 안내는 정리 전 기록이다. 다른 SYSTEM을 가진 before-sermon-20261225 복구본은 유지했다. 전체 28개 중 4개 삭제 후 남은 24개 태그의 digest가 기존과 일치했다. 기존 V3 이름이 필요한 경우 `ollama cp my-theology-bot-v2:latest my-theology-bot-v3:latest`로 복원할 수 있다.

## 구형 모델 6개 삭제 완료 (100%)

사용자 요청으로 my-theology-bot-v2·v3·v4의 before-sermon-20261225 태그와 nae-gen-qwen36:ab, nae-gen-qwen38:ab, qwen3.6:35b-DBMAcode를 삭제했다. 위 복구 태그를 이용한 복원 명령은 더 이상 사용할 수 없다. 전체 24개에서 18개로 줄었으며 남은 모든 태그의 digest 일치와 Ollama show 응답을 확인했다.
