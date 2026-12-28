# AGENTS.md — Trend Research Lab 사이트 작업 규칙 (Codex · Claude Code 공통)

## 역할 분담 (2026-12-06 CEO 명령)
- **CIO·CTO·CMO 업무는 Claude가 맡고, 실행은 Oracle 서버에서 한다**(PC가 꺼져도 돌게). 설계·코드·배포·운영 판단 정리·일일 점검은 Claude 담당.
- **Codex는 확인·보완만 한다.** Claude 작업을 검토하고 빠진 것·오류를 보완하는 역할이며, 새 기능·운영 방식 변경을 먼저 바꾸지 않는다. 보완한 것은 AGENT_LOG에 남겨 Claude가 이어받게 한다.
- **Claude를 쓸 수 없을 때만**(사용량 초과·장애) Codex가 같은 규칙으로 대신 수행하고, Claude가 돌아오면 기록을 넘긴다.
- 매매 주문·카톡·실계좌 등 기존 금지·운영자 확인 규칙은 역할과 무관하게 그대로다.

## CMO 공통 CTA (2026-12-23)
- Claude·Codex는 원고마다 `data/study-cta.txt` 및 `data/studies.json`의 최신 일정을 확인한다. `data/site.json`은 장소·주차·무료 안내·링크, `data/curriculum.json`은 커리큘럼 원본이다. 복사해 둔 과거 CTA·기억·이전 원고를 재사용하지 않는다.
- Oracle의 `tools/cmo_post.py`는 `study_cta.build()`를 원고 생성 시 호출한다. `ops-stats/cta.html`이나 로컬 cta.html은 더 이상 일정 원본으로 사용하지 않는다. 원본을 읽지 못하면 날짜 없이 상시 안내만 쓰고 오류를 기록한다. 투자 글은 외부 게시 초안만 생성한다.

- 12/28: 회차는 **종료 시각**이 지나면 빠지고(`study_cta.ended`), 다음 회차가 없으면 `tools/study_roll.py` 가 커리큘럼·선정 도서에서 자동 등록한다(Actions `study-cta` 매시간). 독서 토론은 날짜를 '예정'으로만 넣으므로 확정되면 `study.py edit <id> --date … --time … --push`. 일정을 다른 파일에 손으로 복사해 두지 않는다.

## 공통 인계 (2026-11-12)
- Claude가 중단되면 Codex도 같은 규칙으로 이어받는다. 시작할 때 [운영 인계](docs/OPERATIONS_HANDOFF.md)를 읽고 최신 실행 기록을 확인한다.
- WTI 관전 기준은 운영자 지시로 **100달러 → 85달러 → 80달러(12/11)**로 바뀌었다. 실제 시세나 과거 기록을 80달러로 덮어쓰지 않는다.
- PC 코드 동기화와 휴대폰 배포 반영을 구분하고, 삼성·회사 PC·휴대폰을 확인하지 않은 채 모두 정상이라고 보고하지 않는다.
- 운영 환경 경로는 C:/projects/trend-lab-site. 과거 문서의 C:/projects/trend-lab 예시는 실제 체크아웃 경로에 맞춘다.

## 운영자 지시 (2026-11-04)
- NH 시세 갱신은 팝업·콘솔 창 없이 실행한다. `scripts/register-nh-quotes.ps1`로 `pythonw.exe --publish --quiet` 작업을 등록하며, GitHub 하위 프로세스도 `CREATE_NO_WINDOW`를 적용한다. 로그인 시 재시작·1분 반복·실패 시 재시도. 상태는 사용자 `.cache/trl-nh-quotes-status.json`에서 확인한다. PC가 꺼져 있거나 절전 중이면 수집할 수 없다.
- KORU·SOXL 현재 시세는 NH HTS/공식 NH API 연동을 우선 확인한다. 화면의 갱신 시각은 한국 시간 조회 시각으로 표시하고 원천 체결 시각과 구분한다. 오래된 가격에 현재 시각만 붙여 현재 시세로 표시하지 않는다.
- NH 현재가 자동 수집: `tools/nh_quotes.py --publish`, 예약 작업 `TRL_NH_Quotes`(1분). 공개 시세만 별도 `quotes` 브랜치 `nh-quotes.json`에 게시하며 `live` 브랜치는 건드리지 않는다. 인증 파일은 로컬 `NH_APP_KEY_FILE` 또는 `D:\Desktop\NH.txt`; 토큰은 저장소 밖 사용자 캐시에만 둔다. 조회 시각이 3분 넘으면 현재 시세로 표시하지 않는다.
- 시황 작성 시 KORU·SOXL은 그 시황 시점의 시간외 가격·정규장 종가 대비 등락률·조회/체결 시각을 새로 확인한다. 이전 시간외 마지막 체결을 현재 가격으로 대신하지 않는다. 주간거래 등 현재 세션 가격을 조회할 수 없으면 확인 불가로 표시한다.
- TRL 변경은 최신 GitHub pull 후 검증·커밋·push까지 진행하고 요청 시 사이트를 연다.

조영근 추세추종 리서치 랩의 공개 랜딩 페이지입니다. GitHub Pages로 배포됩니다.
- 사이트: https://trlab.net/
- 저장소: https://github.com/ingforme82-commits/trend-lab (공개)
- `main`에 push하면 1~2분 뒤 사이트에 반영됩니다. 빌드 과정이 없는 정적 사이트(HTML·CSS·JS + JSON)입니다.

## 🛠 Claude 사용량이 다 찼을 때 — Codex가 PowerShell로 이어받기
**실시간 갱신은 Claude 없이도 돈다.** 속보·시세·주도 섹터·시간대별 강세·수급·프로그램 매매는 Windows 예약 작업 '트렌드랩_속보갱신'(1분마다 `tools/live_news.py`)이 만든다. Claude 사용량 초과로 멈추는 것은 사람이 하던 일(주요 이슈 작성, 관전 포인트 가격대, 중복 묶음 보강, 장애 점검)뿐이고, 아래 명령으로 이어서 한다.

```powershell
$o = "C:\projects\trend-lab\scripts\ops.ps1"
powershell -NoProfile -ExecutionPolicy Bypass -File $o status        # ① 먼저: 예약 작업·사이트 갱신 시각(5분 넘으면 ⚠)·묶이지 않은 중복·KB 키 유무
powershell -NoProfile -ExecutionPolicy Bypass -File $o run           # 갱신이 멈췄으면 수집 1회(그래도 안 되면 예약 작업 '트렌드랩_속보갱신' 확인)
powershell -NoProfile -ExecutionPolicy Bypass -File $o watch -Memo "운영자 문장 그대로" -Soxl 102 -Koru 12 -Push   # 관전 포인트(운영자 메모·가격대)
powershell -NoProfile -ExecutionPolicy Bypass -File $o issue -Tag "📊 오늘 시황" -Title "한 줄 제목" -Points "사실1|사실2|사실3" -Source "출처 이름" -Until 2026-10-30 -Push
powershell -NoProfile -ExecutionPolicy Bypass -File $o issue-remove -Tag "📊 오늘 시황" -Push
powershell -NoProfile -ExecutionPolicy Bypass -File $o alias -Pattern "젤렌스키" -Name "젤렌스키" -Push   # status 의 '묶이지 않은 연속 앞머리'가 실제 발언자일 때만
powershell -NoProfile -ExecutionPolicy Bypass -File $o test
powershell -NoProfile -ExecutionPolicy Bypass -File $o push -Message "무엇을 바꿨는지"
```
- 주요 이슈(`data/headline.json`)는 **사실·수치·출처 이름만**. 매수·매도 권유·목표가는 `issue` 명령이 막는다. 운영자 의견은 `watch -Memo` 로만(운영자 이름으로 표시).
- 묶음(`alias`)은 발언자·기관만. 나라·회사 이름('영국', '엔비디아')은 서로 다른 뉴스가 사라지므로 넣지 않는다(같은 분·비슷한 문장·같은 발언자 2시간 규칙).
- 키·토큰(KB_APP_KEY 등) 값은 출력·커밋 금지. `status` 는 있다/없다만 보여 준다. live 브랜치는 직접 고치지 않는다.
- 시황 업데이트 요청을 받으면: `status` → 사이트의 🏁 주도 섹터·⏱ 시간대별 강세·💰 주도주 수급(외국인·기관·프로그램)·S7 을 보고 한국/미국을 나눠 `issue` 로 올린다.

### 알림(2026-10-30 운영자 결정)
- **카톡은 보내지 않는다 — 예외 없음(2026-11-14 운영자: "카톡 보내지 말라고 했는데 왜 계속 보냄").** `%USERPROFILE%\.kakao_notify\OFF` 를 유지하고, `kakao_notify.notify()`는 OFF면 `force=True`여도 기록만 한다(market-site 094c76c). 아래 11/12 예외 4가지는 **폐지됨** — 다시 켜라는 운영자 명시 지시 전에는 되살리지 않는다. (폐지된 예전 예외 기록: 2026-11-12 운영자 직접 지시): `tools/dart_watch.py deliver()` 로 보내는 ① 실적·IR 공시(조선·반도체 소부장, 케이프 필수)·18시 실적 요약 ② 06:10 새벽 브리핑 요약(`brief_slot.py` KAKAO) ③ 실행 PC 전환 알림(market-site failover) ④ 실시간 점검 '문제'(healthcheck, 같은 영역 5분 넘게 지속 시 한 번·해결 시 한 번) — 이 넷만 카톡 '나에게'(텔레그램 봇이 켜지면 텔레그램). 그 밖의 카톡은 여전히 금지. NH 모의 주문·방문 리포트도 발송 금지이며 `force=True`로 우회하지 않는다. `tools/visit_report.py`는 카톡 모듈을 호출하지 않고 사이트 브리핑만 저장한다. 사용자가 다시 켜라고 명시하기 전에는 재활성화하지 않는다.
- **⚡ 지수 급변(자동)**: `tools/move_issue.py` 가 live_news 마다 24시간 선물(나스닥100 ±1.5%·S&P500 ±1%·코스피200 ±2%)·지수 변곡점을 보고 주요 이슈 맨 위 한 칸(태그 '⚡ 지수 급변(자동)')만 자동으로 갈아 끼운다(30분·0.5%p·새 변곡점 기준). 수동 이슈는 건드리지 않는다.
- **이슈만 텔레그램 개인 알림**: `python tools/tg_alert.py status|setup|find-chat|test`. 변곡점·운영자 가격대 도달/이탈·주도 섹터 1위 교체·NH 모의 주문 시 자동. `~/.tg_notify/.env` 의 `TG_ALERT_ON=1` 전에는 `tools/alert_outbox.log` 미리 보기만. 토큰·chat id 값은 출력·커밋 금지.

### 자주 나는 장애와 대응(2026-10-30 실제 사례)
| 증상 | 원인 | 대응 |
|---|---|---|
| `status` 사이트 갱신 ⚠(5분 넘게 멈춤), 예약 작업 '다음 실행' 비어 있음 | '트렌드랩_속보갱신' 트리거가 '로그온 때만 반복'이라 한 번 끊기면 다시 안 돎 | `powershell -NoProfile -ExecutionPolicy Bypass -File C:\projects\trend-lab\scripts\fix_live_task.ps1` (1분 반복 트리거 추가) → `ops.ps1 run` 으로 즉시 1회 |
| 밤사이 NH 모의 판정(22:35·04:50·04:55)이 기록에 없음, 아침에 예약 작업들이 결과 1 | 노트북 절전·종료(예약 작업 '깨우기' 꺼짐) | 미국장 동안 전원 연결·절전 해제. 놓친 판정은 되돌릴 수 없음 — `market-site\trader\logs\decisions_*.jsonl` 끊긴 시각 확인 |
| NH 잔고 $0, 계좌 끝자리가 바뀜 | NH 모의 계좌가 새로 발급됨(기존 계좌 목록에서 사라짐) | `trader\.venv\Scripts\python nh_tool.py accounts` 로 확인 → 운영자가 NH 포털에서 모의 계좌·자금 확인. 주문은 운영자 확인 전 보내지 않음 |
| KB 응답 확인 | 키는 사용자 환경변수(KB_APP_KEY/SECRET) | `market-site\backend\.venv\Scripts\python market-site\trader\kb_tool.py price 005930` (조회만, 키 출력 없음). Codex 실행 환경이 네트워크 차단이면 메인 노트북 PowerShell 에서 |
| 키움 응답 확인 | 키는 사용자 환경변수(KIWOOM_APP_KEY/SECRET_KEY, 실전용·조회 전용) | `python tools/kiwoom.py` (코스피·코스닥 현재가·1분봉, 키 출력 없음). 키움은 **등록한 IP에서만** 열림 — 다른 PC는 openapi.kiwoom.com 에서 IP 등록 전엔 자동으로 건너뜀. `kt…`(주문) API는 모듈에서 막혀 있고 쓰지 않는다. 키움에는 뉴스 API 없음 |
| 한투 응답 확인 | 키는 사용자 환경변수(KIS_APP_KEY/KIS_APP_SECRET, 조회 전용) | `python tools/kis.py` (코스피 지수 + 최근 뉴스 제목, 키 출력 없음). 뉴스(종합 시황/공시 제목)는 live_news 출처로 들어가며 출처 표기는 실제 언론사. 토큰 재발급은 알림·횟수 제한이 있어 캐시 재사용. 주문·계좌 TR(TT·VT·CT…)은 모듈에서 막힘 |
| LS 응답 확인 | 키는 keystore(LS_APP_KEY/LS_APP_SECRET, 조회 전용) | `python tools/lsapi.py` (코스피·삼성전자, 키 출력 없음). t1102·t1511 시세 TR만 허용(주문·계좌 TR 막힘). 출력 필드명은 키 발급 뒤 실제 응답으로 확인 |
| KB 와 Oracle | KB증권은 해외 IP 오픈API 차단(공지) — Oracle(일본 리전)에서 불가 | KB 조회는 PC에서만. 서버 keys.env 에 KB 키 두지 않음(11/15 삭제) |
| NH 선물 확인 | market-site ~/.nhplug 설정·토큰 공유(조회 전용) | `python tools/nhfut.py` (코스피200 주간·야간선물 최근월, CME E-mini S&P·나스닥). 현재가 API는 부호가 비어 있어 기간별 시세(dayPeriod)의 부호 있는 전일 대비를 씀, 야간은 주간 종가 대비. 시세 경로만 허용 |
| 4개 증권사 한 번에(PC·Oracle) | 키: 환경변수 → `~/.config/trendlab/keys.env`(TRL_KEYS_FILE, 권한 600) → Windows 레지스트리 (tools/keystore.py) · 토큰·캐시: Windows %LOCALAPPDATA%/trendlab, 리눅스 ~/.local/state/trendlab | `python3 tools/brokers_check.py` (키 값 출력 없음, 종료코드 0=전부 정상). PC 키를 Oracle로: `python tools/keys_export.py` → scp → 서버 chmod 600 → PC 파일 삭제. 키움은 서버 공인 IP 등록 필요, KB는 Oracle에서 TCP 시간 초과 이력(11/15 Codex) |
| 텔레그램·RSS 수집 시각 | 수집은 `live_news.py` 가 돌 때 같이 됨 | 텔레 저장본 `market-site\tg_research\data\tgr.sqlite3`(messages.collected_at, UTC), RSS `tools\rss_cache.json` 수정 시각 |

## 최신 운영 인계
- 매매·계좌·자동매매(NH·KB) 관련 인계는 **공개 저장소에 두지 않습니다** → 비공개 market-site `docs/` (2026-10-28 코덱스 인계도 그쪽으로 옮김).
- 사이트 개선 남은 일(2026-10-28 점검):
  1. ✅ 시간외 시세(10/28 완료): `tools/extended.py` → SOXL·KORU 점검 칸 🌙 줄(EWY는 KORU 행). 정규장 값은 그대로, 시간외는 따로
  2. ✅ 방문 통계(12/20 완료): `visit_report.get()` 실패 = None(확인 불가) · `count.js`는 전송 성공 뒤에만 오늘 방문 표시 저장(실패 시 다음에 다시 셈, tests/test_count_retry_1220.cjs) · 매일 08:13 KST 슬랙 보고 `tools/slack_visits.py`(오라클 `bash scripts/oracle_slack_visits_install.sh install`)
  3. ✅ 속보 홍보 글 필터(10/28 완료): live_news.JUNK 자기 홍보 말투, tests/test_junk.py

## 🛡 속보 갱신 멈춤 방지 (2026-11-29 사고 후)
- 사고: 11/29 02:55 커밋에서 `tools/newsgroup.py` 한글이 `??`로 깨져 저장(Windows PowerShell 인코딩) → 정규식 오류 → Oracle 속보 갱신 02:57~17:34 정지.
- **코드 파일은 반드시 UTF-8로 저장.** PowerShell에서는 `Set-Content -Encoding utf8`(또는 `Out-File -Encoding utf8`)을 쓰고, 기본 인코딩으로 저장하지 않는다.
- PC마다 한 번: `git config core.hooksPath .githooks` → tools·*.py 커밋 전에 `tests/test_tools_guard.py`(전체 불러오기·한글 깨짐·대체 동작)가 돌고, 실패하면 커밋을 막는다.
- main push 때 GitHub Actions `tools-guard` 가 같은 검사를 한다(빨간 X·메일). 
- `live_news.py`는 newsgroup이 깨져도 묶기·분류 없이 갱신을 계속한다(`ng()`·`ng_group()`, 로그에 '⚠ newsgroup 불러오기 실패').
- 갱신 멈춤 확인: live 브랜치 마지막 커밋 시각(`속보 갱신 MM-DD HH:MM`)과 news.json `runtime.source_revision`. 멈춘 시각 직전 main 커밋부터 의심한다.

## 🌐 번역 자동 연동 (2026-12-05 운영자 "추가되는 것들도 항상 연동")
- 화면에 한국어를 새로 넣으면(문구·data/*.json 내용·JS로 그리는 칸) 같은 커밋에서 `i18n-ui.js` 에 9개 언어(en·ja·zh-hans·zh-hant·fr·de·vi·id·ar)를 함께 넣는다. 숫자는 `{0}`, 요일은 `({w})` 키.
- 빠뜨려도 GitHub Actions `i18n-sync` 가 main 변경 때·매일 03:17 KST 에 화면을 열어 찾고(`tools/i18n/scan_missing.py`) 빠진 언어만 기계 번역으로 채워 올린다(`tools/i18n/autofill.py`, `"_mt": 1` 표시). 사람 번역은 덮어쓰지 않는다 — 고칠 때는 값을 고치고 `_mt` 를 지운다.
- 속보·텔레그램·브리핑 기사 문장은 매분 바뀌므로 번역표에 넣지 않고 화면 자동번역에 맡긴다.
- `tools/i18n/gen_ui.py` 로 다시 생성하지 않는다(de·vi·id·ar·자동 보강분이 지워진다).

## 📐 추세 상태 · 📌 주요 이슈 예약 (2026-12-20 운영자)
- `#trendState`「📐 추세 상태」: 나스닥100 선물·나스닥 종합·S&P500·코스피·코스닥의 현재가·5일선·위/아래(%)·기준일만. 「롱·숏·매수 구간」 같은 판단 문구는 쓰지 않는다(CLO 검토). 운영자 메모(👀 관전 포인트) 칸은 화면에서 뺐다.
- 🚫 **마감 시황에 숫자를 늘어놓지 않는다(2026-12-28 운영자, CTO·CIO·CMO 공통).** 「12월 28일 마감 시황 | 코스피 5,139.09(-2.05%) · 코스닥 +0.06% · 외국인 +5,294억 · 프로그램 +6,268억」 같은 제목·본문 금지 — 지수·수급·프로그램 수치는 운영자가 직접 본다. 마감 원고 자동 생성(`cmo_post.py` 마감·1540 보관)은 없앴다. 15:47 마감 카드는 그날의 재료·보도·섹터 흐름을 말로만 적는다. 다시 넣지 않는다.
- 📌 주요 이슈는 Claude 예약 작업이 평일 15:47(🇰🇷 국내 마감)·23:47(🇺🇸 미국장 장중) KST 에 `python3 tools/ops.py issue ... --push` 로 올린다 — 사실·수치·보도 출처만.

## 🧠 분석 채널 요약 (2026-12-19 운영자 "텔레그램 분석 채널 글 요약해서 올리자")
- 자동 화면은 사실·수치만이라는 원칙의 **운영자 승인 예외**: `data/ai_digest.json` → 사이트 `#aiDigest`「🧠 분석 채널 요약 · AI 요약」.
- 만드는 법 두 가지: ① Claude 예약 작업(하루 3번)이 `tools/ai_digest.py collect`로 재료를 보고 요약 작성 ② 오라클 `scripts/oracle_ai_digest_install.sh install`(키 `ANTHROPIC_API_KEY`, 모델 claude-haiku-5-5, 08:05·15:45·22:05 KST, 슬랙에도).
- 어느 쪽이든 `tools/ai_digest.py check` 통과해야 올린다: 채널 해석은 「○○는 ~로 봄」으로 출처를 붙이고, 매수·매도 권유·목표가·링크 금지, 원문 길게 옮기지 않기. 36시간 지난 요약은 화면에서 숨김.
- 중요한 글 위주(12/27 운영자 "스포츠 기사 제외, 중요한 글들 위주"): 지수·수급·금리·유가·반도체·정책·이익 전망에 영향이 큰 글만 고른다. 스포츠·연예·인사말·앱 알림·개인 실험담은 뺀다. 주말·휴장일에는 `collect --hours 72` 로 직전 거래일 글까지 넓혀 보고, 지난 글은 문장에 날짜를 적는다.
- ⏰ 시각 표시(12/24 운영자 "저녁인데 오전 시황이면 시간이 안 맞고"): Claude 예약 요약은 매일 07:43·15:43·21:43 KST. 화면 머리에 「새벽·오전·오후·저녁 요약」(작성 시각 기준)을 붙이고, 11시간 넘게 새 요약이 없으면 「⚠ 지난 요약」(36시간 넘으면 숨김). 요약 문장도 최근 글을 앞에 둔다.
- 🧭 채널별 시장 시각(12/19 22:40 운영자 "출처 밝히고 다른 전문가 의견으로"): `views` = 채널·증권사가 밝힌 시장 방향(상승·하락·중립) 최대 6개, 「~로 봄」+출처. 상승·하락·중립을 고르게 담고 한쪽만 고르지 않는다. 개별 종목 매수·매도·목표가 제외. 화면에 "각 채널·증권사의 의견이며 이 사이트의 판단이 아닙니다." 표시.

## 📅 미국 실적·IPO 일정 — 원본 하나 (2026-12-19 운영자 "지난건 지우고 최신으로 · 하나의 원본으로")
- **원본은 `data/earnings.json` 하나.** `items` = 실적(자동), `ipos` = IPO(사람이 넣음 — date·market_date·sym·title·timing·note·source·priority). `data/checkpoints.json` 에 kind "ipo" 를 넣지 않는다(사이트가 읽지 않음).
- 새 일정 받기: 오라클 cron 3시간마다 `tools/earnings_cal.py --push`(Finnhub·야후 교차, 앞 45일) — 설치 `bash scripts/oracle_earnings_install.sh install`, 확인 `… status`, 즉시 `… now`. IPO 는 보존된다.
- 지난 일정 지우기: 한국 날짜가 오늘 이전이면 파일에서 뺀다 — 오라클 갱신 때 + GitHub Actions `earnings-prune`(매시간, 키 없이). 화면도 한국 날짜 < 오늘은 그리지 않는다. 발표 당일만 실제치 표시.
- 화면 「… 기준」이 12시간 넘게 안 바뀌면 「⚠ 갱신 지연」 — 오라클 cron 을 먼저 확인.

## 반드시 지킬 것
0. **블로그 분석 글·시황 리포트는 사이트에서 뺐습니다(2026-10-28 운영자 결정).** `publish.py`는 꺼져 있고, posts/·report.js·블로그 CTA 도구(make_cta·make_intro·txt2html)는 지웠습니다. 다시 넣지 않습니다.
1. **답변·문구는 한국어.** 사이트 문구는 쉬운 말로 씁니다.
2. **투자 권유 금지(유사투자자문).** 매수·매도 권유, 목표가, 종목 추천, 수익 보장 표현은 쓰지 않습니다. 사실·수치·일정·교육 내용만 씁니다.
3. **개인정보.** 참석자 이름은 '참석자'로 익명 처리하고, 운영자 본인 코멘트는 '운영자'로 표시합니다. 아이만 나온 사진은 올리지 않습니다. 사진을 내려 달라는 요청이 오면 바로 내립니다(`study.py hide-photo`).
4. **비밀 정보 금지.** 카카오·텔레그램 키, 토큰, `.env`는 이 저장소에 절대 넣지 않습니다(공개 저장소).
5. **표현.** '모임'이 아니라 **'그룹 스터디'**라고 씁니다. 정기 스터디 회차는 2026년 5월부터 이어서 셉니다(5/9=1회 … 10/17=6회, 11/14=7회). 독서 토론은 따로 셉니다(10/26=1회).
6. **`live` 브랜치는 건드리지 않습니다.** 메인 PC 예약 작업이 10분마다 속보(`news.json`)를 올리는 자동 브랜치입니다.
7. **사이트 밖으로 내보내는 링크를 만들지 않습니다.** 속보·뉴스에는 출처 이름만 텍스트로 적고 원문 링크는 달지 않습니다. 방문자 동선의 목표는 사이트 → 오픈채팅 → 오프라인 그룹 스터디입니다. 다만 **속보·뉴스 영역(띠, 속보 목록, 차트 창)에는 홍보 문구를 끼워 넣지 않습니다** — 뉴스에 집중해 오래 머무르고 많이 클릭하게 하는 것이 우선입니다(2026-10-27 운영자 결정). 오픈채팅·스터디 안내는 첫 화면, 그룹 스터디 칸, 성향 테스트 결과에서 합니다.
8. 커밋하기 전에 `git pull --rebase`로 최신본을 받습니다. 메인 PC 자동 작업과 다른 PC 작업이 같은 `main`에 올라갑니다.
9. **시세 공급사 이름은 화면에 쓰지 않습니다(2026-12-07 운영자).** 야후 파이낸스·한국투자증권(KIS)·NH투자증권·네이버·나스닥·Finnhub 같은 **시세 데이터 공급사**는 코드와 주석에만 남기고 화면에는 찍지 않습니다 — 보는 사람에게 중요한 정보가 아닙니다. 대신 **언제 값인지를 반드시 적습니다**: 체결·조회 시각, 기준이 되는 종가, 그리고 지금 체결이 아니면 '마지막 체결'이라고. 화면 기준은 네 가지입니다 — **시점 표시 · 정확성 · 신속성 · 가시성.** 한눈에 들어오게 짧게 씁니다.
   - **정렬·배치를 설명하는 문구도 쓰지 않습니다.** "현재 세션 등락률 높은 순", "앤트로픽 고정 · 그 뒤" 같은 안내는 빼세요. 순서는 보면 알 수 있고, 설명은 자리만 차지합니다.
   - 예외 ① **뉴스·속보의 보도 출처**(연합뉴스·로이터·CNBC 등)는 7번 규칙대로 그대로 적습니다. 누가 보도했는지는 사실의 일부입니다.
   - 예외 ② **거래 시장·세션 이름**(KRX·넥스트레이드(NXT)·통합·프리마켓·애프터마켓·오버나이트·정규장)은 적습니다. 공급사가 아니라 그 가격이 어디서 붙은 값인지이고, 값의 뜻 자체를 바꿉니다.
10. **작업·배포 명령은 오라클 서버(bash)를 기본으로 씁니다(2026-12-11 운영자).** 작업 경로 `~/projects/trend-lab-site`.
    오라클에는 GitHub push 권한이 이미 있고 5분마다 자동 `pull`이 돌아 충돌이 적습니다. 저장소를 고치고 올리는 일은 전부 여기서 합니다.
    - **PowerShell(운영자 PC)은 그 PC에서만 되는 일에만 씁니다**: 로컬 파일 받기·옮기기(다운로드·`scp`), Windows 예약 작업
      (`TRL_Asia_Quotes` 등), 화면을 눈으로 보는 확인(390px·1280px), PC에만 있는 자격증명·키 작업.
    - PowerShell이 필요하면 **왜 PC에서만 되는지 한 줄로 밝히고** 그 명령만 따로 적습니다. 두 환경 명령을 섞어 적지 않습니다.
    - 운영자에게 명령을 드릴 때는 **어느 창에 붙여넣는지 먼저 적습니다**(「오라클」 또는 「PC PowerShell」).

## 구조
| 파일 | 내용 |
|---|---|
| `index.html` · `style.css` · `app.js` | 메인 페이지. 시세, 체크포인트, 시황 피드, 성향 테스트, 그룹 스터디, 아카이브, 커리큘럼, 도서 |
| `news.js` | 맨 위 '주요 시황' 띠 + 실시간 속보·지수 반응. `live` 브랜치 `news.json`(텔레 34개 채널 — 속보 3 + 섹터·뉴스 16 + 증권사 시황·전략 15 — + Seeking Alpha·CNBC·MarketWatch·Investing·연합뉴스·한국경제 RSS)과 Hyperliquid 5분봉 |
| `count.js` | 방문자 집계(abacus 카운터 `trendlab-ing82`). `?me=1`로 연 브라우저는 세지 않음 |
| `study.html` | 회차별 기록 페이지(`study.html?id=2026-08-08`) |
| `data/studies.json` | **그룹 스터디 회차 전체(지난 기록과 예정).** 날짜·주제·사진·후기 |
| `data/site.json` | 공지 띠(`notice`), 카톡 링크, 장소, 주차, 시리즈 이름·규칙 |
| `data/curriculum.json` | 정기 스터디 연간 커리큘럼 |
| `data/books.json` | 독서 토론 선정 도서 10권(`study`에 회차 id를 넣으면 날짜가 연결됨) |
| `data/checkpoints.json` | 이번 주 시장 체크포인트(지난 날짜는 자동으로 숨김) |
| `study/<id>/` | 회차별 사진(웹용 1600px, 메타데이터 제거) |
| `data/growth.json` · `study/growth/` · `tools/growth_photos.py` | 📒 가치 투자 성장 스토리(아카이브 칩, `study.html?id=growth`): 운영자 개인 공부 사진. **운영자 외 얼굴은 모두 모자이크**. `detect` → `review`(내 PC 확인 페이지에서 본인 상자만 지움·놓친 얼굴 추가) → `apply --push`. 원본·작업 파일(boxes.json)은 저장소 밖 |
| `study.py` | 일정 수정, 새 회차, 사진·후기 올리기, 공지 띠 |
| `tools/chan_weekly.py` | 📐 추세 흐름 주봉(12/13, 보기 전용): 정규장 주봉 72주 → `data/weekly.json`(Actions `weekly-bars.yml` 3시간마다, 키 없이) + live 브랜치 `weekly.json`(오라클 live_news, 바뀐 때만). 사이트는 종목마다 최근 값. 사이트 카드 「일봉 \| 주봉」 전환, 5주선·20주선. 판정·시그널은 일봉만. **가격 칸 규칙(12/13 운영자, 일봉·주봉 공통)**: 선 색 = 칸 색. 주봉 칸 = 현재가(그 봉 색 양봉 빨강·음봉 파랑 점선)·5주선(검정)·20주선(황토 주황). 일봉 칸(12/14) = 5일선(검정)·추세 저항선(황금, 채널 상단선의 오늘 값 — 돌파 뒤에도 황금 점선으로 이어 그림)·전고점(진한 빨강)·전저점 지지(청록). 전고점·전저점 = 직전 고점·저점 하나씩(`chPivots`: 앞뒤 2봉보다 높은/낮은 봉 중 그 뒤로 넘지·깨지지 않은 것, 현재가 위/아래로 날짜가 가장 가까운 것 — 넘으면 그 위 고점으로 바뀜). 화면 안 최고점·최저점이 전고점·전저점과 다르면 같은 색 옅은 점선만(칸 없음). 일봉엔 현재가 칸·선 없음(카드 글자로 보임). 채널 위로 올라선 종목은 옛 채널 하단선 생략. **주봉 저항(12/18 운영자 "주봉 저항 확실히")**: 이번 주 제외 주봉 고점(앞뒤 2주보다 높은 봉) 중 현재가 위 가장 가까운 것 — 주봉 칸에 진한 빨강 점선+칸, 일봉 칸에 자주색 점선+칸(`t-wres`, 서버 `chan.wk_res`가 붙인 값 — 일봉만 볼 땐 주봉 자료를 따로 받지 않음), 범례에 거리(%). 자동매매 분할 매도 저항(market-site `long_pick.next_res`)과 같은 규칙. **주봉 오른쪽 칸(12/20 운영자 확정, 헷갈리지 말 것)**: 5주선(검정)·20주선(황토 주황)·**주봉 고점**(진한 빨강 = 주봉 저항, 없으면 주봉 전고점)·**주봉 저점**(청록) **4개만**. 현재가 칸은 없음(카드 위에 크게 표시 — 현재가 점선만 남김). 주봉 저점 = `chWkSup`: **일봉 전저점(chPivots — 일봉 차트 청록 칸과 같은 값)을 그 날이 든 주에 그대로** 찍는다. 일봉 전저점이 없을 때(신저가 구간 인버스 등)·주봉 화면 밖일 때만 `chWkLow`(앞뒤 한 주보다 낮고 그 뒤 깨지지 않은 가장 가까운 주봉 저점, 진행 중인 주 제외). **차트 아래 설명 줄 없음(12/20 운영자 "멘트 불필요 · 차트만 보고 직관적으로")**: 일봉·주봉 모두 범례(현재가·5주선 위/아래·주봉 고점·저점 %)·「주봉 · 시간외 포함 · ○○ KST 받음 · 추세 판정은 일봉 기준」·「주봉 저항 ○○(+%)」·「상승 지지선 ○ → ○」·마이크론 「일봉 전고점 아래 · 주봉 고점 저항」 줄을 그리지 않는다 — 가격은 오른쪽 칸 색으로만. 종목·섹터·지수 모두 같음. 다시 넣지 않는다. |
| `tools/ext_board.py` | 🌙 미국 시간외 시세판(프리·애프터마켓, 야후 1분봉 마지막 체결, 정규장 종가 대비): 주요 ETF·대형주 18개 + 화제 미국 종목, 3분 캐시. 브리핑 칸에 표시, ±5%·±10% 첫 돌파는 속보 목록에 '시간외 시세'로(종목·세션·단계당 1번) |
| `tools/moves.py` | 변곡점 감지(1분봉 10분·30분 급변, 평소 변동폭의 4배 이상) + 직전 15분 관련 뉴스 연결. 🔴 빨간 점은 이 뉴스에만 |
| `data/site.json` spotlight · `spot.py` | 🔥 이번 주 화제 종목(주 단위로 on/off, 추천 아님 표시). `python spot.py on TSLA --name 테슬라 ... --push` / `off` |
| `data/sectors.json` · `tools/sector_watch.py` | 섹터 시세 감시(🤖 trlab AI(12/20 자체 구성: 앤트로픽·스페이스X·엔비디아 등 12종목, ETF 아님)·사이버보안·미국/한국 반도체·원전·미국 원전SMR·방산·2차전지·조선·바이오 9개 섹터, 105종목(사이버보안은 ETF 3개 포함), 사이트에서는 접힌 카드 → 누르면 종목). 하루 ±3%·3개월 고점 돌파·52주 신고가 3% 이내가 생기면 속보 목록에 '섹터 시세'로. 섹터를 늘리려면 sectors.json에 추가 |
| `tools/brief.py` · `data/briefs.json` | 📋 시장 브리핑: 실시간 요약(news.json brief) + 매일 12시 기록(visit_report가 저장·push). 사이트에서 지난 기록·연속 화제·섹터 평균 변화로 후속 확인 |
| `tools/market_extra.py` | 해외 지수(니케이·상하이·CSI300·항셍·대만EWT·DAX·CAC40·유로스톡스50), 화제 종목 시세, 최근 24시간 많이 나온 종목 |
| `data/notes.json` · `note.py` | 변곡점 '💡 해석' 노트(운영자가 쓴 해석). 자동 화면은 사실·수치만, 해석은 노트로만 |
| `tools/live_news.py` · `tools/visit_report.py` | 메인 PC 전용(텔레 수집기·카톡 모듈 필요). 예약 작업이 실행 |

## 자주 하는 작업
```bash
pip install -r requirements.txt          # Pillow (사진 줄이기용)

python study.py list                                           # 회차 목록
python study.py edit 2026-11-30 --date 2026-11-23 --push        # 날짜 변경(id는 처음 날짜 그대로)
python study.py edit 2026-11-14 --title "..." --theme "..." --summary "..." --push
python study.py edit 2026-11-30 --date-note "11/23로 앞당겨질 수 있습니다" --push   # 미정 안내('' 이면 지움)
python study.py new 2026-12-12 --series regular --no 8 --title "캔들 패턴 · 종·시·저·고" --push
python study.py new 2026-12-28 --series book --no 3 --title "책 제목" --book "『책』 — 저자" --push
python study.py photos 2026-11-14 "사진폴더" --cover 3 --push   # 촬영 시각 순 정렬, GPS 제거
python study.py notes 2026-11-14 후기.txt --push               # '## 소제목', '! 핵심', '> 참석자: 말'
python study.py hide-photo 2026-08-08 5 --push                 # 5번째 사진 내리기
python study.py notice "📢 안내 문구" --until 2026-11-21 --push / notice --clear --push
python note.py add --from "2026-10-27 00:40" --to "2026-10-27 01:00" --assets WTI BRENT --title "..." --text "..." --push
```
JSON을 직접 고쳐도 됩니다. 고친 뒤에는 `python -m json.tool data/studies.json > /dev/null`으로 형식을 확인하고 커밋·push 합니다.

## 다른 PC에서 쓰는 법
```bash
git clone https://github.com/ingforme82-commits/trend-lab.git
cd trend-lab && pip install -r requirements.txt
```
- (2026-11-10~) 메인 PC 없음. 모든 PC가 `C:\projects\market-site\failover\setup_pc.ps1`로 같은 예약 작업을 등록하고, 깃허브 역할 패를 가진 PC 한 대만 실제로 실행합니다(속보 갱신·방문 리포트·브리핑 포함, 중복 전송 없음). 패 PC가 10분 끊기면 다른 PC가 넘겨받습니다. 자세히: market-site `failover/README.md`.
- 미리보기: `python -m http.server 8000` 후 http://localhost:8000. 로컬 주소는 방문자로 세지 않습니다.

## 확인 방법
- JS 문법: `node --check app.js news.js count.js`
- 화면: 휴대폰 너비(390px)와 PC(1280px) 둘 다 확인합니다. 가로 스크롤이 생기면 안 됩니다.

## 운영자 문구 선호 (2026-10-29)
- 메인 상단 뉴스 요약에는 상승·하락 색상 규칙 설명을 넣지 않습니다. 국내 주식 표는 상승 빨강·하락 파랑으로 표시합니다.
- 운영자 코멘트는 운영에 꼭 필요한 내용만 짧게 씁니다. 계산 오류나 구현 상세는 공개 뉴스 문구에 넣지 않습니다.

## 상단 시황 운영 (2026-10-29)
- 상단 띠는 장 진행에 따라 최신 데이터로 자동 갱신합니다: KST 15:30 이후 KRX 마감, 20:00 이후 NXT 마감과 미국 프리장, 미국 정규장 개장(뉴욕 현지 09:30) 이후 미국장 현황을 우선 표시합니다.
- 속보·시세 데이터가 갱신되면 상단도 바로 다시 그리며, 비정규장 데이터는 체결 시각이 오래됐을 수 있음을 표시합니다.

## 운영자 지시 (2026-11-02)
- WTI는 기준선(12/11 운영자 변경: **80달러**) 하향 이탈 자체를 중요 변곡점으로 보고 관련 뉴스를 확인합니다. 변동률·3분 유지 조건 없이 관측한 이탈 시각에 기록합니다.
- 카카오톡 알림은 더 보내지 않습니다. 이전 NH 모의 주문 알림 예외도 해제합니다. 카톡 중단 파일을 유지합니다.

## 실시간 경로(11/16 운영자)
- `tools/rt_kis.py`: KIS 웹소켓 실시간 체결 → 저장소 밖 `rt.json`. **키당 접속 1개·동시 3종목**(11/16 확인) → Oracle 서버에서만 실행(PC에서 돌리면 서버 접속이 끊김). KRX 정규장 09:00~15:30 코스피·코스피200·코스닥, **NXT 프리 08:00~09:00·애프터 15:30~20:00 삼성전자·SK하이닉스·SK스퀘어(통합 체결 H0UNCNT0, 사이트 '넥스트레이드 체결' 표시, 11/18 운영자 "넥장까지 실시간")**, 그 밖은 SOXL·SKHY·KORU.
- `tools/rt_serve.py`: 127.0.0.1:8787 `/rt` + Cloudflare 무료 빠른 터널 → 주소를 news.json `rt_url` 로 → 사이트 `app.js loadRt()` 가 2초마다.
- 설치: 서버에서 `bash scripts/oracle_rt_setup.sh`(systemd `trl-rt_kis`·`trl-rt_serve`), 자동 업데이트는 `scripts/oracle_autopull_install.sh` 의 root 소유 고정 사본). 11/22 보안: 서버는 저장소 스크립트를 직접 실행하지 않고, 실행 사용자 sudo 는 실시간 재시작 한 줄만(`scripts/oracle_harden.sh`) — 관리 작업은 별도 관리 사용자로. 서버 주소·사용자명은 이 공개 저장소에 쓰지 않는다.
- `tools/srcscore.py`: 출처 점수판(성공률·일치율·응답 시간·신선도) — 증권사 교차 확인·달러 출처 순서를 자동 조정. `python tools/srcscore.py` 로 표 확인.
