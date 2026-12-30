# N47 round27 收尾编排：分步部署 -> 线上验收 -> 回填台账/交接文档 -> 白名单提交推送
# 用 -SkipDeploy 可跳过部署阶段（部署已跑完且部署日志里已有 "=== DEPLOY ALL OK ==="）。
param([switch]$SkipDeploy)
$ErrorActionPreference = 'Stop'
$root = 'F:\soft\00selfmade\Flux_3Dtripmap'
$log = Join-Path $root 'reports\_n47_r27_finalize.log'
$deployLog = Join-Path $root 'reports\_n47_r27_deploy.log'
$onlineLog = Join-Path $root 'reports\_n47_r27_online_check.log'

function W([string]$t) { $t | Out-File -FilePath $log -Encoding utf8 -Append }

W ("=== finalize start " + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + " ===")

# --- 1) 分步部署 ---
if ($SkipDeploy) {
    W '--- PHASE 1 deploy skipped (-SkipDeploy) ---'
} else {
    W '--- PHASE 1 deploy ---'
    & (Join-Path $root 'reports\_n47_r27_deploy.ps1') 2>&1 | ForEach-Object { W ([string]$_) }
}
$dt = Get-Content $deployLog -Raw
if ($dt -notmatch '=== DEPLOY ALL OK') { W 'DEPLOY_NOT_OK'; exit 2 }
W 'DEPLOY_ALL_OK'

# --- 2) 线上验收（含 Cloudflare 清缓存 + 逐字节比对）---
W '--- PHASE 2 online check ---'
$out = & py -3 -X utf8 (Join-Path $root 'reports\_n47_r27_online_check.py') 2>&1
$code = $LASTEXITCODE
$out | Out-File -FilePath $onlineLog -Encoding utf8
Get-Content $onlineLog | ForEach-Object { W ([string]$_) }
W ("ONLINE_EXIT=" + $code)
if ($code -ne 0) { W 'ONLINE_FAILED'; exit 4 }

# --- 3) 回填台账第 54 条 + 交接文档 §11 ---
W '--- PHASE 3 ledger backfill ---'
$out2 = & py -3 -X utf8 (Join-Path $root 'reports\_n47_r27_ledger.py') 2>&1
$code2 = $LASTEXITCODE
$out2 | ForEach-Object { W ([string]$_) }
W ("LEDGER_EXIT=" + $code2)
if ($code2 -ne 0) { W 'LEDGER_FAILED'; exit 5 }

# --- 4) 白名单提交 + 推送 ---
W '--- PHASE 4 commit + push ---'
Set-Location $root
git add -- build/deploy_aiec.py docs/plan-national-map-2026-12-20.md docs/handoff-2026-12-30-n47-round27-locate-permission-guide.md reports/_n47_r27_deploy.ps1 reports/_n47_r27_online_check.py reports/_n47_r27_ledger.py reports/_n47_r27_finalize.ps1 2>&1 | ForEach-Object { W ([string]$_) }
W ("ADD_EXIT=" + $LASTEXITCODE)
git diff --cached --stat 2>&1 | ForEach-Object { W ([string]$_) }
$msg = 'docs(ledger): N47 台账第54条回填 round27 部署/线上验收/推送回执 + 部署脚本分块续传加固'
git commit -m $msg 2>&1 | ForEach-Object { W ([string]$_) }
W ("COMMIT_EXIT=" + $LASTEXITCODE)
git push origin main 2>&1 | ForEach-Object { W ([string]$_) }
W ("PUSH_EXIT=" + $LASTEXITCODE)
git log --oneline -3 2>&1 | ForEach-Object { W ([string]$_) }
git status -sb 2>&1 | ForEach-Object { W ([string]$_) }
W ("=== finalize done " + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + " ===")
exit 0
