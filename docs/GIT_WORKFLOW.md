# Git 동기화와 오류 복구

## 2026-12-07 확인 결과

- 현재 세션에서 `git pull --rebase`는 `cannot open '.git/FETCH_HEAD': Permission denied`로 실패했다. fetch 단계에서 멈췄으므로 rebase 충돌이 원인이라는 증거는 없다.
- `.git` ACL에서 쓰기 거부 항목을 확인했다. 이 세션의 권한 명세도 `.git`을 읽기 전용으로 지정하고 있다. ACL의 생성 주체는 확인하지 않았다.
- 로컬 `pull.rebase=false`는 명령행 `--rebase`로 덮어쓸 수 있다. 이 설정은 FETCH_HEAD 권한 오류의 원인이 아니다.
- `AGENTS.md`에는 Codex 편집 금지나 Claude 승인 의무가 없다.

## 작업 가능한 실행 환경

저장소 폴더와 Git 메타데이터에 쓰기, GitHub 네트워크 접근, 기존 GitHub 인증이 허용된 세션이 필요하다. 현재 세션의 관리 정책은 저장소 문서로 변경할 수 없다. 앱/조직의 권한 설정 담당자가 이 프로젝트의 Git 쓰기를 허용한 환경에서 새 세션을 시작한다. 개인 PC의 일반 PowerShell에서도 사용자에게 해당 권한이 있는지 확인할 수 있다.

샌드박스·관리자 정책과 프로젝트 지침은 별개다. [OpenAI 공식 보안 문서](https://learn.chatgpt.com/docs/security)를 참고한다. 이 절차는 ACL 제거·소유권 탈취·보안 기능 비활성화를 수행하지 않는다.

## 표준 순서

```powershell
Set-Location C:\projects\trend-lab-site
git status --short --branch
powershell -NoProfile -File scripts/git-sync.ps1
```

스크립트는 main 여부와 진행 중인 작업·충돌을 확인한 뒤 다음 명령을 실행한다. 전역 설정을 변경하지 않는다.

```powershell
git pull --rebase --autostash origin main
```

추적 중인 미커밋 변경은 임시 보관 후 복원된다. 추적하지 않는 새 파일은 임시 보관하지 않으며 원격 파일과 겹치면 Git이 중단할 수 있다. 해당 파일을 저장소 밖의 사용자 백업 위치에 보존한 뒤 재시도한다. 다른 작업자가 같은 체크아웃에서 Git을 실행 중이면 먼저 조정한다.

변경을 검증한 뒤 작업한 파일만 `git add`하고 커밋·일반 push한다. 문서만 바꾸었다면 `git diff --check`와 변경 내용 검토를 한다. 코드 변경은 AGENTS.md의 관련 검사를 수행한다. 커밋 직전에도 위 동기화를 실행한다.

## 오류별 대응

| 오류 | 대응 |
|---|---|
| FETCH_HEAD / index.lock 생성 권한 거부 | 실행 환경의 Git 쓰기 권한을 확인한다. rebase 옵션 변경으로 해결되지 않는다 |
| 네트워크·인증 오류 | 권한이 허용된 환경에서 GitHub 연결과 기존 인증을 확인한다. 토큰을 명령행·문서에 넣지 않는다 |
| rebase 충돌 | `git status`에서 충돌 파일을 확인하고 양쪽 변경을 반영한 뒤 해당 파일 `git add`, `git rebase --continue` |
| autostash 복원 충돌 | rebase가 끝났는지 `git status`로 확인한다. 파일을 해결·검증하고 `git stash list`의 보관본을 확인한다. rebase가 끝났으면 `rebase --continue`를 실행하지 않는다 |
| 기존 rebase·merge 진행 중 | 새 pull을 반복하지 않는다. 기존 작업을 먼저 확인하고 해결한다 |
| push가 non-fast-forward로 거부됨 | 새 원격 변경을 다시 rebase하고 검증한 후 일반 push한다 |

rebase를 취소해야 한다면 현재 충돌 수정분을 먼저 보존하고 `git rebase --abort`를 사용한다. 보관본은 복원·내용 대조 전 삭제하지 않는다. 잠금 파일은 실제 Git 프로세스가 없는지 확인하기 전 삭제하지 않는다. `reset --hard`나 강제 push로 다른 변경을 없애지 않는다.

## 완료 기준

실제 pull 성공·충돌 없음·변경 검증·선택한 파일 커밋·일반 push 성공을 각각 확인한다. 현재 세션은 권한 오류 때문에 pull·커밋·push 완료 상태가 아니다. 스크립트 작성과 문법 검사만으로 Git 권한 문제가 해제됐다고 보고하지 않는다.
