# N48 round30 提交与推送（白名单 add，禁止 git add -A）
#   用法：powershell -File reports\_n48_commit.ps1
#   提交前需先跑 reports\_n48_docs.py（台账第 57 条 + handoff 文档）
$ErrorActionPreference = 'Continue'
Set-Location F:\soft\00selfmade\Flux_3Dtripmap
$log = 'reports\_n48_git.log'
"=== N48 GIT $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ===" | Out-File -FilePath $log -Encoding utf8
function Say($m) { $m | Out-File -FilePath $log -Append -Encoding utf8; Write-Output $m }

$files = @(
  'shared/app.css', 'shared/app.js', 'shared/index_template.html', 'README.md',
  'app/native/installer.nsi', 'app/native/tripmap.rc', 'app/README.txt', 'app/tripmap.exe',
  'reports/_n48_release.py', 'reports/_n48_responsive.py', 'reports/_n48_fix2.py',
  'reports/n48_responsive_probe.mjs', 'reports/n48_responsive.json',
  'reports/_n48_shots.mjs', 'reports/_n48_tojpg.py', 'reports/_n48_diag.mjs',
  'reports/_n48_run.ps1', 'reports/_n48_docs.py', 'reports/_n48_commit.ps1',
  'reports/_n48_receipt.py', 'reports/_n48_push_state.txt', 'reports/_n47_gates.ps1',
  'reports/pack_app.py', 'reports/check_n44_app_package.py',
  'docs/img/sketch-national.jpg', 'docs/img/sketch-national.png',
  'docs/img/sketch-henan.jpg', 'docs/img/sketch-henan.png',
  'docs/img/sketch-kaifeng-city.jpg', 'docs/img/sketch-kaifeng-city.png',
  'docs/img/map-henan.jpg', 'docs/img/map-henan.png',
  'docs/img/phone-sketch.jpg', 'docs/img/phone-sketch.png',
  'docs/img/phone-detail.jpg', 'docs/img/phone-detail.png',
  'docs/plan-national-map-2026-12-20.md',
  'docs/handoff-2026-12-31-n47-round30-release-1.1.0-responsive-layout.md'
)

Say '--- git add（白名单） ---'
$missing = @()
foreach ($f in $files) {
  if (Test-Path $f) { git add -- $f | Out-Null } else { $missing += $f }
}
if ($missing.Count -gt 0) { Say ('缺失（跳过）: ' + ($missing -join ', ')) }
$staged = (git diff --cached --name-only) -join ', '
Say ('STAGED: ' + $staged)

$msg = 'release(v1.1.0.0): 窄屏/手机端排版重排 + 版本升级 + README 重写

- 窄屏排版（根因重排，不做缩小）：#topbar 改横向滚动（原来单行 flex 不滚动，
  1024/1280 宽时右侧「来源说明」等按钮直接掉出屏幕）、侧栏改覆盖抽屉、
  #detail 改贴底底部抽屉（52/58/62vh）、#legend ≤1400 自动收起并贴左上、
  南海插图缩到右上、导览条收窄、#mapNote 窄屏换短句（保留 id 与「地图示意图」字面量）。
- 新增 syncNarrowLayout()：窄屏默认收起侧栏与图层栏，切回宽屏自动恢复，
  同档位不覆盖用户手动开合。
- 新增门禁 reports/n48_responsive_probe.mjs：8 视口 × 11 类几何判据
  （无横向溢出 / 顶栏可滚到末 / 侧栏收起 / 图层栏折叠 / 抽屉贴底且有内容 /
  地图内容区中心不被 UI 遮挡 / 浮层不重叠 / 非纯色 / 无 JS 报错）。
- 版本号 1.0.0.0 → 1.1.0.0（宿主 exe 版本资源、NSIS 安装器、便携包、README）。
- README 重写：去掉空泛形容，改为「具体事实 + 为什么这么取舍」，换入新版截图 6 张。

Co-Authored-By: MiniMax Code <noreply@minimax.com>'

Say '--- git commit ---'
$commitOut = git commit -m $msg 2>&1 | Out-String
$commitOut | Out-File -FilePath $log -Append -Encoding utf8
$commitRc = $LASTEXITCODE
Say "COMMIT EXIT=$commitRc"
if ($commitRc -ne 0) { Say '=== GIT FAILED (COMMIT) ==='; exit 1 }
$newHead = (git rev-parse --short HEAD).Trim()
Say "HEAD=$newHead"

Say '--- git push ---'
$pushOut = git push origin main 2>&1 | Out-String
$pushOut | Out-File -FilePath $log -Append -Encoding utf8
$pushRc = $LASTEXITCODE
Say "PUSH EXIT=$pushRc"
if ($pushRc -eq 0) {
  $state = "已推送成功：commit $newHead → origin/main（$(Get-Date -Format 'yyyy-MM-dd HH:mm')）"
} else {
  $state = "推送失败（EXIT=$pushRc），commit $newHead 已留在本地 main，待网络恢复后 git push origin main 重试：$(($pushOut -replace '\s+',' ').Trim())"
}
$state | Out-File -FilePath 'reports\_n48_push_state.txt' -Encoding utf8
Say ('PUSH STATE: ' + $state)
Get-ChildItem app\*.zip, app\*.exe | ForEach-Object { Say ('ARTIFACT {0} {1}' -f $_.Name, $_.Length) }
Say "=== GIT DONE $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ==="
