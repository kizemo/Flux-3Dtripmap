# 2026-12-18c 收口链：等门禁链 ALLDONE -> 跑 r89 探针 -> 落盘汇总
# 判据一律读日志正文，不看 exit code（脚本恒 exit 0）
$ErrorActionPreference = 'Continue'
$R = 'G:\SH_tripmap\build'
$sum = Join-Path $R '_gates_water_summary.txt'
$out = Join-Path $R '_r89_final.txt'
$red = Join-Path $R '_r89_red.txt'
$probeLog = Join-Path $R 'logs\probe_r89.log'

$deadline = (Get-Date).AddMinutes(45)
$waited = 0
while ((Get-Date) -lt $deadline) {
  $c = Get-Content $sum -Raw -ErrorAction SilentlyContinue
  if ($c -and $c -match 'ALLDONE') { break }
  Start-Sleep -Seconds 10
  $waited += 10
}
"=== GATES SUMMARY (waited ${waited}s) ===" | Out-File $out -Encoding utf8
Get-Content $sum | Out-File $out -Append -Encoding utf8

"=== GATES STEP TAILS ===" | Out-File $out -Append -Encoding utf8
Get-ChildItem "$R\logs\gates_water\*.log" | ForEach-Object {
  "--- $($_.Name) ---" | Out-File $out -Append -Encoding utf8
  Get-Content $_.FullName | Select-Object -Last 6 | Out-File $out -Append -Encoding utf8
}

"=== PROBE R89 ===" | Out-File $out -Append -Encoding utf8
node "$R\_probe_r89.mjs" *> $probeLog
$rc = $LASTEXITCODE
"PROBE_EXIT=$rc" | Out-File $out -Append -Encoding utf8
Get-Content $probeLog | Out-File $out -Append -Encoding utf8

# 汇总红项：FAIL / 失败 / 判据失败
$lines = @()
$lines += (Get-Content $sum)
$lines += (Get-Content $out)
$lines | Select-String -Pattern 'FAIL|失败|FAILS|Error|error' | ForEach-Object { $_.Line } | Out-File $red -Encoding utf8

"FINISHED $(Get-Date -Format o)" | Out-File $out -Append -Encoding utf8
