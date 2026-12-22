# NH 토큰 단일화 (Codex → Claude 리뷰)
상태: 구현 검토 브랜치, 운영 적용 전. 실 NH 호출/발급/주문은 실행하지 않았다.

## 계약
- 유일한 소스: trend-lab-site/tools/nh_token.py (market-site도 이 경로를 import).
- canonical: ~/.nhplug/token-<sha256(trimmed appkey|authURL)[:12]>.json. 브랜드/키별 격리. 발급 메타는 .state.json, 동일 scope flock 잠금.
- 소비자는 읽기만, 거부 시 상태와 로그만 기록. 만료/무효/통신 실패 시 새 발급/주문 재시도 금지. Windows는 NH 조회도 건너뜀.
- 발급은 Linux에서 issuer-host 파일의 호스트명이 실제 hostname과 일치할 때만. 발급 시도 직전 cooldown 저장, 실패도 30분 대기. 정시 06:25에 2시간 초과 잔여면 skip; recover는 정상 토큰을 건드리지 않는다.
- 기존 캐시 두 개는 이관 검증에만 이용(정규화 파일 및 CR 파일, 필요시 --include-own). 최신 후보부터 운영 시세 조회로 실제 유효성을 검증. 네트워크 오류는 중단. 옛 자체 토큰은 동일 키임이 확인된 경우만 명시적 include. 기존 파일을 지우거나 복제하는 것은 하지 않는다. 이후 모든 기존 프로세스가 반드시 종료되어야 한다.

## 운영 전환 순서 (Claude/운영자 전용)
1. 두 PR을 함께 리뷰. 운영 시간 중 무중단 전환을 시도하지 말고, 안전한 점검 창을 정한다. 모든 NH 사용 프로세스/cron/Windows 작업의 목록 확인, 기존 발급·수집·매매 프로세스 일시 중지. 오래된 rt_serve와 다른 venv의 직접 nhplug 호출도 포함.
2. Windows: TRL_NH_Quotes 및 NH_MOCK_* / NH모의_* 작업 중지·비활성화. failover 설치 코드는 비활성화/실행 차단. 다른 간접 NH 예약 작업 및 로컬 키/SDK 직접 발급 경로도 확인.
3. 두 저장소 버전을 맞춰 배포하되 아직 서비스/cron 실행 금지. Oracle 실제 Python/venv 및 SDK 0.4.x 인터페이스 확인. 백업 auth.py.bak/client.py.bak의 버전과 본문 확인 후 원본 파일 복원 또는 검증된 동일 SDK 재설치. 패치된 모듈을 메모리에 보유한 프로세스가 남으면 안 됨. NHPLUG_AUTH_URL/BASE_URL/keys.env/.env의 정규화된 앱키/브랜드가 동일한지 비밀 출력 없이 확인. 토큰 캐시 디렉터리 기본값 사용.
4. 전용 서비스 사용자로: umask 077; mkdir -p ~/.nhplug; hostname > ~/.nhplug/issuer-host; chmod 600 ~/.nhplug/issuer-host
5. Oracle 실제 venv python으로 tools/nh_token.py migrate (동일 키임을 확인한 과거 자체 캐시 포함 시에만 --include-own). migrate는 발급하지 않는다. 채택 실패 시 정지. 최근 발급 30분 경과 확인 후 승인된 복구만 실행.
6. 기존 ~/trendlab/nh_token_issue.py cron을 *교체*하고 중복 추가하지 않는다. 06:25 KST에 절대경로 python 및 tools/nh_token.py scheduled. 무효/만료 복구를 원하면 같은 모듈 recover만 10분마다 실행. KST 확인 후 cron 등록. 구 스크립트/cron은 실행 금지.
7. 서비스 재개 전에 아래 승인 테스트. 정상이면 시세/인증 watch/자동 경로 순으로 재시작. OPERATOR 매매 규칙 및 주문 경로는 그대로 둔다.

## 검증 (실계정 주문 금지)
- python -m unittest discover -s tests -p 'test_nh*.py' -v (오프라인 21건 통과)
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
