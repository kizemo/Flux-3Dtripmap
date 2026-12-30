$ErrorActionPreference = 'Continue'
$root = 'F:\soft\00selfmade\Flux_3Dtripmap'
Set-Location $root
$finLog = Join-Path $root 'reports\_n47_r28_finalize.log'
$log = Join-Path $root 'reports\_n47_r29_docs_run.log'
"DOCS-WAIT start $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')" | Out-File -FilePath $log -Encoding utf8

$deadline = (Get-Date).AddMinutes(60)
$fin = ''
while ((Get-Date) -lt $deadline) {
  Start-Sleep -Seconds 15
  if (Test-Path $finLog) {
    $fin = Get-Content $finLog -Raw -ErrorAction SilentlyContinue
    if ($fin -match 'FINALIZE DONE' -or $fin -match 'ABORT') { break }
  }
}
if (-not $fin) { 'DOCS-WAIT TIMEOUT' | Out-File -FilePath $log -Append -Encoding utf8; exit 90 }
if ($fin -notmatch 'FINALIZE DONE') {
  'ABORT: finalize did not reach DONE; no docs' | Out-File -FilePath $log -Append -Encoding utf8
  $fin | Out-File -FilePath $log -Append -Encoding utf8
  exit 91
}
if ($fin -notmatch 'GATES ALL GREEN') {
  'ABORT: gates not all green; no docs' | Out-File -FilePath $log -Append -Encoding utf8
  exit 92
}
"FINALIZE DONE + GATES GREEN $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')" | Out-File -FilePath $log -Append -Encoding utf8
$fin | Out-File -FilePath $log -Append -Encoding utf8

$out = & py -3 -X utf8 'reports\_n47_r29_docs.py' 2>&1 | Out-String
$out | Out-File -FilePath $log -Append -Encoding utf8
"DOCS_EXIT=$LASTEXITCODE" | Out-File -FilePath $log -Append -Encoding utf8
& git status --short -- 'docs' 'shared/app.js' 'reports/n47_probe.mjs' 2>&1 | Out-File -FilePath $log -Append -Encoding utf8
"DOCS-CHAIN DONE $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')" | Out-File -FilePath $log -Append -Encoding utf8
exit 0
