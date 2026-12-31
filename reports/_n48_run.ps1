# N48 round30 收口链：全量 13 步门禁 → 新版截图 → PNG 转 JPG → NSIS 安装器
#   用法：powershell -File reports\_n48_run.ps1
#   门禁日志：reports\_n47_gates.log；本链日志：reports\_n48_chain.log
$ErrorActionPreference = 'Continue'
Set-Location F:\soft\00selfmade\Flux_3Dtripmap
$chainLog = 'reports\_n48_chain.log'
"=== N48 RUN $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ===" | Out-File -FilePath $chainLog -Encoding utf8
function Say($m) { $m | Out-File -FilePath $chainLog -Append -Encoding utf8; Write-Output $m }

# ---------- ① 全量 13 步门禁 ----------
Say '--- 全量 13 步门禁 ---'
$gateOut = powershell -NoProfile -File reports\_n47_gates.ps1 2>&1 | Out-String
$gateOut | Out-File -FilePath $chainLog -Append -Encoding utf8
$gateLines = Get-Content 'reports\_n47_gates.log'
$steps = @()
foreach ($l in $gateLines) {
  if ($l -match '^.*?=>\s*EXIT=(-?\d+)\s*$') { $steps += [pscustomobject]@{ line = $l; rc = [int]$Matches[1] } }
}
if ($steps.Count -eq 0) {                 # 旧日志只有裸 EXIT= 行时退回按裸行解析
  foreach ($l in $gateLines) {
    if ($l -match '^EXIT=(-?\d+)\s*$') { $steps += [pscustomobject]@{ line = $l; rc = [int]$Matches[1] } }
  }
}
Say ('GATE STEPS: ' + (($steps | ForEach-Object { $_.line }) -join ' | '))
if ($steps.Count -eq 0) {
  Say 'GATE: 日志里解析不到任何步骤结果，无法判定'
  Say '=== RUN FAILED (GATE PARSE) ==='
  exit 1
}
if ($steps.Count -lt 13) {
  Say ('GATE: 只解析到 ' + $steps.Count + ' 步，少于应有的 13 步，判为日志不完整')
  Say '=== RUN FAILED (GATE INCOMPLETE) ==='
  exit 1
}
$bad = @($steps | Where-Object { $_.rc -ne 0 })
if ($bad.Count -gt 0) {
  Say ('GATE 有失败步骤: ' + (($bad | ForEach-Object { $_.line }) -join ' | '))
  Say '=== RUN FAILED (GATE) ==='
  exit 1
}
Say ('GATE 全绿：' + $steps.Count + ' 步 EXIT=0')

# ---------- ② 新版截图 ----------
Say '--- 新版截图 ---'
$shotOut = node reports\_n48_shots.mjs 2>&1 | Out-String
$shotOut | Out-File -FilePath $chainLog -Append -Encoding utf8
$shotRc = $LASTEXITCODE
Say "SHOTS EXIT=$shotRc"
if ($shotRc -ne 0) { Say '=== RUN FAILED (SHOTS) ==='; exit 1 }

# ---------- ③ PNG -> JPG ----------
Say '--- PNG 转 JPG ---'
$jpgOut = py -3 -X utf8 reports\_n48_tojpg.py 2>&1 | Out-String
$jpgOut | Out-File -FilePath $chainLog -Append -Encoding utf8
$jpgRc = $LASTEXITCODE
Say "JPG EXIT=$jpgRc"
if ($jpgRc -ne 0) { Say '=== RUN FAILED (JPG) ==='; exit 1 }

# ---------- ④ NSIS 安装器 ----------
Say '--- NSIS 安装器 ---'
$mk = 'C:\Program Files (x86)\NSIS\makensis.exe'
if (-not (Test-Path $mk)) { $mk = 'C:\Program Files (x86)\NSIS\Bin\makensis.exe' }
if (-not (Test-Path $mk)) { Say 'makensis 不存在'; Say '=== RUN FAILED (NSIS) ==='; exit 1 }
Push-Location app\native
& $mk -V2 installer.nsi *> '..\..\reports\_n48_makensis.log'
$mkRc = $LASTEXITCODE
Pop-Location
Say "MAKENSIS EXIT=$mkRc"
if ($mkRc -ne 0) {
  Get-Content 'reports\_n48_makensis.log' -Tail 30 | Out-File -FilePath $chainLog -Append -Encoding utf8
  Say '=== RUN FAILED (NSIS) ==='; exit 1
}
Get-Content 'reports\_n48_makensis.log' -Tail 6 | Out-File -FilePath $chainLog -Append -Encoding utf8

# ---------- ⑤ 产物清点 ----------
Say '--- 产物 ---'
Get-ChildItem app\*.zip, app\*.exe, app\tripmap.exe | ForEach-Object {
  Say ('ARTIFACT {0} {1} {2}' -f $_.Name, $_.Length, $_.LastWriteTime.ToString('yyyy-MM-dd HH:mm'))
}
Say "=== RUN DONE $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ==="
