# NH 토큰 단일화 (Codex → Claude 리뷰)
상태: 구현 검토 브랜치, 운영 적용 전. 실 NH 호출/발급/주문은 실행하지 않았다.

## 계약
- 유일한 소스: trend-lab-site/tools/nh_token.py (market-site도 이 경로를 import).
- canonical: ~/.nhplug/token-<sha256(trimmed appkey|authURL)[:12]>.json. 브랜드/키별 격리. 발급 메타는 .state.json, 동일 scope flock 잠금.
- 소비자는 읽기만, 거부 시 상태와 로그만 기록. 만료/무효/통신 실패 시 새 발급/주문 재시도 금지. Windows는 NH 조회도 건너뜀.
- 발급은 Linux에서 issuer-host 파일의 호스트명이 실제 hostname과 일치할 때만. 발급 시도 직전 cooldown 저장, 실패도 30분 대기. 정시 06:25 및 필수 10분 recover 모두 실제 만료 또는 거부된 토큰만 발급한다. 정상 토큰은 잔여시간이 2시간 미만(60초 미만 포함)이어도 교체하지 않는다. 동일 scope flock 및 영속 30분 cooldown을 사용한다.
- 기존 캐시 두 개는 이관 검증에만 이용(정규화 파일 및 CR 파일, 필요시 --include-own). 최신 후보부터 운영 시세 조회로 실제 유효성을 검증. 네트워크 오류는 중단. 옛 자체 토큰은 동일 키임이 확인된 경우만 명시적 include. 기존 파일을 지우거나 복제하는 것은 하지 않는다. 이후 모든 기존 프로세스가 반드시 종료되어야 한다.

## 운영 전환 순서 (Claude/운영자 전용)
1. 두 PR을 함께 리뷰. 운영 시간 중 무중단 전환을 시도하지 말고, 안전한 점검 창을 정한다. 모든 NH 사용 프로세스/cron/Windows 작업의 목록 확인, 기존 발급·수집·매매 프로세스 일시 중지. 오래된 rt_serve와 다른 venv의 직접 nhplug 호출도 포함.
2. Windows: TRL_NH_Quotes 및 NH_MOCK_* / NH모의_* 작업 중지·비활성화. failover 설치 코드는 비활성화/실행 차단. 다른 간접 NH 예약 작업 및 로컬 키/SDK 직접 발급 경로도 확인.
3. 두 저장소 버전을 맞춰 배포하되 아직 서비스/cron 실행 금지. Oracle 실제 Python/venv 및 SDK 0.4.x 인터페이스 확인. 백업 auth.py.bak/client.py.bak의 버전과 본문 확인 후 원본 파일 복원 또는 검증된 동일 SDK 재설치. 패치된 모듈을 메모리에 보유한 프로세스가 남으면 안 됨. NHPLUG_AUTH_URL/BASE_URL/keys.env/.env의 정규화된 앱키/브랜드가 동일한지 비밀 출력 없이 확인. 토큰 캐시 디렉터리 기본값 사용.
4. 전용 서비스 사용자로: umask 077; mkdir -p ~/.nhplug; hostname > ~/.nhplug/issuer-host; chmod 600 ~/.nhplug/issuer-host
5. Oracle 실제 venv python으로 tools/nh_token.py migrate (동일 키임을 확인한 과거 자체 캐시 포함 시에만 --include-own). migrate는 발급하지 않는다. 채택 실패 시 정지. 최근 발급 30분 경과 확인 후 승인된 복구만 실행.
6. 기존 ~/trendlab/nh_token_issue.py cron을 *교체*하고 중복 추가하지 않는다. 06:25 scheduled와 10분 recover는 **둘 다 필수**. Oracle 운영 사용자/venv로 `bash scripts/oracle_nh_token_install.sh --dry-run` 확인 후 승인된 전환 창에서만 `bash scripts/oracle_nh_token_install.sh --apply`. 스크립트는 사용자 crontab의 알려진 구 발급 명령 및 줄 끝에 정확히 `# trl-nh-token`으로 태그된 기존 예약 줄을 제거하고, 새 정시/복구 두 줄만 설치한다. 반복 적용해도 동일하다. 유사 이름의 미확인 wrapper, 시스템 cron 충돌(활성 /etc/cron.d/trl-nh-token 포함)은 임의 삭제하지 않고 중단한다. 그런 경우 기존 시스템 작업을 승인된 전환 창에서 운영자가 먼저 제거한 뒤 재실행한다. 운영자는 별도로 sudo crontab -l, 다른 서비스 계정 crontab, systemctl list-timers --all, 구 발급 wrapper 및 별도 venv를 확인하고 중복 제거해야 한다. 구 스크립트/cron 실행 금지. 설치가 토큰 발급을 호출하지 않는다.
7. 서비스 재개 전에 아래 승인 테스트. 정상이면 시세/인증 watch/자동 경로 순으로 재시작. OPERATOR 매매 규칙 및 주문 경로는 그대로 둔다.

## 검증 (실계정 주문 금지)
- python -m unittest discover -s tests -p 'test_nh*.py' -v (12/23 SDK 0.4.2 원본 소스 포함 오프라인 31건 통과; SDK가 없는 환경에서는 원본 소스 통합 1건 skip).
- market-site/trader 테스트와 backend 게이트는 운영 venv에서 실행. SDK auth/client 원본 콜백 구현과 다른 버전 호환 확인.
- 같은 사용자/venv로 다음 read-only 점검; issuer cron/정시 발급과 겹치지 않게 한다.
```bash
cd ~/projects/trend-lab-site
PY=python3  # 실제 운영 venv의 절대경로로 변경
"$PY" tools/nh_token.py status
before=$("$PY" -c 'import sys;sys.path.insert(0,"tools");import nh_token as n;print(n.cache_path().stat().st_mtime_ns)')
"$PY" tools/brokers_check.py
"$PY" tools/brokers_check.py
after=$("$PY" -c 'import sys;sys.path.insert(0,"tools");import nh_token as n;print(n.cache_path().stat().st_mtime_ns)')
test "$before" = "$after" && echo 'PASS: token mtime unchanged' || echo 'FAIL: token changed'
```
추가: NH 선물 조회 성공 및 KORU/SOXL, 계좌 조회, 인증 관문 정상 확인; 발급 로그 증가 0, 오류 0. 실제 주문 테스트 금지.
실패 시 자동 주문 및 신규 issuer 중단 유지, 원인 파악 후 하나의 발급 경로만 복구. 단순 롤백으로 구 패치와 새 cron을 동시에 켜지 않는다.

## 2차 보완 (12/22)
- 연속조회 fee_pnl은 SDK 직접 paginate 대신 공용 sdk_paginate 사용. 구 백엔드 진단 도구는 등록된 동일 scope의 기존 토큰만 읽고 OAuth 경로 차단.
- 1시간 관찰: 실제 운영 venv로 `python tools/nh_token_audit.py --observe-seconds 3600`. 정상 잔여시간이 충분하고 정시 갱신과 겹치지 않을 때 실행한다. brokers_check 두 번의 NH 결과, 키움 상태, 토큰 mtime 전후, 발급 로그 변경 여부를 보고한다. 발급 로그 변경 자체를 실패로 보며 로그 원문/토큰 값은 출력하지 않는다.
- 시장 데이터와 매매 계정은 실제 Oracle에서 확인해야 한다. 시장/종목별 재주문 규칙 변경 없음.
- trade_journal은 `logs/trade_journal_system_failures.csv`를 별도 생성하고 체결·FIFO·신호 손익에는 섞지 않는다. 계좌·체결 조회의 명시적 네트워크 오류만 최대 3회(총 시도) 재시도; 인증 오류·주문은 대상 아님.

## Claude 리뷰 후속
- nh_tool import와 모든 sdk_call에서 bind_sdk를 호출한다. SDK auth/client/root 콜백을 읽기 전용으로 묶는다. 내부 paginate도 검증하며 호환성 불일치는 fail closed.
- extended/chan은 거부 시 발급/재호출하지 않고 기존 대체 시세 흐름을 유지하며 rt_serve는 인증 오류 회차를 건너뛴다.
- market-site PR #5 base는 feature/trader-nh-mock. 실제 Oracle에서 `git -C ~/projects/market-site branch --show-current` 확인 후만 전환. 다르면 PR 재검토.
- 주말 전환 전까지 merge·설치·발급·주문 금지.

## Claude 2차 재검증 — 12/23
- 리뷰 기준 b0f8938/d49d41d보다 최신 PR에서 필수 recover, 선발급 제거 및 루프 보호를 반영했다. 기존 `# trl-nh-token` 예약 줄 교체 및 미확인 wrapper 차단을 fake crontab으로 반복 검증했다.
- 시장 PR #5: GitHub base는 `feature/trader-nh-mock` (`f113417c76f844e5591b71edc7c0a8fbec8472f2`), head `0aa16aa75727d4d1f9ec351f2d55930765da05ee`의 직접 부모 계보는 `d49d41d` → `8ad6f86` → base다. 따라서 이 base에 이미 3개 커밋을 쌓은 상태(17 changed files), 별도 rebase 미실행. 실제 Oracle 브랜치가 일치하는 경우에만 전환한다.

### NH SDK 0.4.2 소스 호환성 증거
공식 PLUG-OpenAPI/nhplug-sdk 고정 소스 커밋 `fb33bae865809ff16b8599c9977cd50d7a75cc76`:
- [버전 0.4.2 선언](https://github.com/PLUG-OpenAPI/nhplug-sdk/blob/fb33bae865809ff16b8599c9977cd50d7a75cc76/nhplug/__init__.py#L26-L40)
- [call 시그니처 및 반환 규약](https://github.com/PLUG-OpenAPI/nhplug-sdk/blob/fb33bae865809ff16b8599c9977cd50d7a75cc76/nhplug/client.py#L238-L261): cts, cts_flag, timeout, want_meta 인자를 받고 want_meta=True인 경우 (data, Meta)를 반환한다.
- [Meta 및 has_next](https://github.com/PLUG-OpenAPI/nhplug-sdk/blob/fb33bae865809ff16b8599c9977cd50d7a75cc76/nhplug/client.py#L176-L235): cts/cts_flag와 has_next, 응답 헤더/본문 fallback을 확인.
- [원본 paginate의 반복 방식](https://github.com/PLUG-OpenAPI/nhplug-sdk/blob/fb33bae865809ff16b8599c9977cd50d7a75cc76/nhplug/client.py#L351-L367): cts 및 cts_flag를 다음 call에 전달, has_next=False 또는 반복 cts에서 종료. 공용 sdk_paginate도 이 계약대로 구현하며 조회 경로만 허용한다. fee_pnl은 max_pages=30으로 호출. 공용 래퍼는 SDK paginate 전체 API를 재현하는 것이 아니라 현재 호출자의 조회 요구에 맞춘다.
- [SDK 원본 인증 재시도](https://github.com/PLUG-OpenAPI/nhplug-sdk/blob/fb33bae865809ff16b8599c9977cd50d7a75cc76/nhplug/client.py#L268-L292): bind_sdk가 get_token/clear_token을 대체하여 강제 재발급과 재전송을 차단한다.
- 위 커밋의 Python 패키지 소스를 임시 로컬 경로에 읽어 와 실제 client.call 및 Meta를 사용한 오프라인 통합 테스트 통과: HTTP POST 전체 mock, 2페이지 전달 헤더 확인, 마지막/중복 cts 종료, 토큰 거부 시 POST 1회, 파일 mtime 유지. Oracle SDK 원본 설치 및 실제 계정 호출은 미검증. 원본 SDK 코드를 저장소에 포함하지 않았다.
- rt_serve 회귀 테스트: 첫 종목 TokenError 시 다음 종목 처리, 실패 캐시 미저장, 다음 요청 정상 회복. HTTP 서버 기동/실거래 없음.
- 총 35개 오프라인 테스트 통과(trend-lab 31 + market-site 4). 실제 발급/주문/cron 실행 없음.
