$ErrorActionPreference = 'Continue'
$root = 'F:\soft\00selfmade\Flux_3Dtripmap'
Set-Location $root
$gateLog = Join-Path $root 'reports\_n47_gates.log'
$log = Join-Path $root 'reports\_n47_r28_finalize.log'
"GATE-WAIT start $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')" | Out-File -FilePath $log -Encoding utf8

# 1) 等门禁跑到 DONE（最多 90 分钟）
$deadline = (Get-Date).AddMinutes(90)
$done = $false
while ((Get-Date) -lt $deadline) {
  Start-Sleep -Seconds 20
  if (Test-Path $gateLog) {
    $txt = Get-Content $gateLog -Raw -ErrorAction SilentlyContinue
    if ($txt -match '=== DONE') { $done = $true; break }
  }
}
if (-not $done) {
  "GATE-WAIT TIMEOUT (no DONE marker)" | Out-File -FilePath $log -Append -Encoding utf8
  exit 90
}
"=== GATES DONE $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ===" | Out-File -FilePath $log -Append -Encoding utf8
Get-Content $gateLog | Out-File -FilePath $log -Append -Encoding utf8

# 2) 校验 12 步全部 EXIT=0
$txt = Get-Content $gateLog -Raw
$exits = [regex]::Matches($txt, 'EXIT=(-?\d+)') | ForEach-Object { [int]$_.Groups[1].Value }
"EXIT LIST: $($exits -join ',') count=$($exits.Count)" | Out-File -FilePath $log -Append -Encoding utf8
if ($exits.Count -ne 12) {
  "ABORT: expected 12 steps, got $($exits.Count)" | Out-File -FilePath $log -Append -Encoding utf8
  exit 91
}
if (($exits | Where-Object { $_ -ne 0 }).Count -gt 0) {
  "ABORT: some step failed" | Out-File -FilePath $log -Append -Encoding utf8
  exit 92
}
"GATES ALL GREEN (12/12 EXIT=0)" | Out-File -FilePath $log -Append -Encoding utf8

# 3) 分步部署
function Step($name, [string[]]$a) {
  $line = "----- $name -----"
  $line | Out-File -FilePath $log -Append -Encoding utf8
  $out = & 'py' @a 2>&1 | Out-String
  $out | Out-File -FilePath $log -Append -Encoding utf8
  $code = $LASTEXITCODE
  "EXIT=$code" | Out-File -FilePath $log -Append -Encoding utf8
  Write-Host "$name => EXIT=$code"
  return $code
}
$c1 = Step 'deploy --index'  @('-3', '-X', 'utf8', 'build\deploy_aiec.py', '--index')
$c2 = Step 'deploy --region cn' @('-3', '-X', 'utf8', 'build\deploy_aiec.py', '--region', 'cn')
$c3 = Step 'deploy --region sh' @('-3', '-X', 'utf8', 'build\deploy_aiec.py', '--region', 'sh')
$c4 = Step 'deploy --region henan' @('-3', '-X', 'utf8', 'build\deploy_aiec.py', '--region', 'henan')
if ($c1 -ne 0 -or $c2 -ne 0 -or $c3 -ne 0 -or $c4 -ne 0) {
  "ABORT: deploy step failed" | Out-File -FilePath $log -Append -Encoding utf8
  exit 93
}

# 4) 清 Cloudflare 边缘缓存
$cp = Step 'purge cf' @('-3', '-X', 'utf8', 'build\_purge_cf.py')

# 5) 线上核对：标记 + 响应头
Start-Sleep -Seconds 8
try {
  $r = Invoke-WebRequest -Uri 'https://www.aiec.fun/tripmap/cn/index.html' -UseBasicParsing -TimeoutSec 60
  $pp = $r.Headers['Permissions-Policy']
  $cc = $r.Headers['cf-cache-status']
  $marker = ($r.Content -match 'GEO_TITLE_POLICY')
  "ONLINE len=$($r.RawContentLength) marker=$marker cf-cache=$cc permissions-policy=$pp" | Out-File -FilePath $log -Append -Encoding utf8
} catch {
  "ONLINE CHECK ERROR: $($_.Exception.Message)" | Out-File -FilePath $log -Append -Encoding utf8
}
"FINALIZE DONE $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')" | Out-File -FilePath $log -Append -Encoding utf8
exit 0
