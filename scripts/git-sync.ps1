# 최신 main을 받고 미커밋 변경을 복원한다. 커밋과 push는 별도로 수행한다.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $repoRoot
try {
    $branch = git branch --show-current
    if ($LASTEXITCODE -ne 0) { throw 'Git 저장소 확인 실패.' }
    if ($branch -ne 'main') { throw 'main에서만 실행합니다. 현재 브랜치 작업을 먼저 확인하세요.' }
    foreach ($state in @('rebase-merge', 'rebase-apply', 'MERGE_HEAD', 'CHERRY_PICK_HEAD', 'REVERT_HEAD')) {
        $statePath = git rev-parse --git-path $state
        if ($LASTEXITCODE -ne 0) { throw 'Git 작업 상태 확인 실패.' }
        if (Test-Path -LiteralPath $statePath) { throw "진행 중인 Git 작업이 있습니다: $state. docs/GIT_WORKFLOW.md를 확인하세요." }
    }
    $conflicts = @(git diff --name-only --diff-filter=U)
    if ($LASTEXITCODE -ne 0) { throw '충돌 확인 실패.' }
    if ($conflicts.Count -gt 0) { throw '미해결 충돌이 있습니다. git status로 확인하세요.' }
    Write-Host '최신 main 동기화: 추적 파일의 미커밋 변경은 autostash로 임시 보관합니다.'
    Write-Host '추적하지 않는 파일은 autostash 대상이 아닙니다. 충돌하면 별도 보존 후 다시 실행하세요.'
    git pull --rebase --autostash origin main
    if ($LASTEXITCODE -ne 0) {
        throw '동기화 실패. 위 Git 오류와 docs/GIT_WORKFLOW.md를 확인하세요. 변경 삭제나 자동 초기화는 하지 않았습니다.'
    }
    $conflicts = @(git diff --name-only --diff-filter=U)
    if ($LASTEXITCODE -ne 0) { throw '복원 후 충돌 확인 실패.' }
    if ($conflicts.Count -gt 0) { throw 'autostash 복원 충돌이 있습니다. 동기화 완료로 처리하지 않습니다.' }
    git status --short --branch
    if ($LASTEXITCODE -ne 0) { throw '최종 상태 확인 실패.' }
    Write-Host '동기화 완료. 변경 검증 후 작업 파일만 커밋하고 일반 push하세요.'
}
catch {
    Write-Error $_ -ErrorAction Continue
    exit 1
}
finally {
    Pop-Location
}
