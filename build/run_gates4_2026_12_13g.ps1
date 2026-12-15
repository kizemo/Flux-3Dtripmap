$ErrorActionPreference = 'Continue'
$R = 'G:/SH_tripmap/build'
$sum = "$R/_gates4_g_summary.txt"
"run started $(Get-Date -Format o)" | Out-File -FilePath $sum -Encoding utf8

# wait for batch 3 (lod + render probes) to finish
$deadline = (Get-Date).AddSeconds(1500)
while ((Get-Date) -lt $deadline) {
  $s = Get-Content "$R/_gates3_g_summary.txt" -Raw -ErrorAction SilentlyContinue
  if ($s -match 'ALLDONE') { break }
  Start-Sleep -Seconds 15
}
"wait_done $(Get-Date -Format o)" | Out-File -FilePath $sum -Append -Encoding utf8

function Step($name, $exe, $argList, $log) {
  & $exe @argList *> $log
  $code = $LASTEXITCODE
  $tail = (Get-Content $log -Tail 14) -join ' | '
  "$name EXIT=$code :: $tail" | Out-File -FilePath $sum -Append -Encoding utf8
}

Step 'verify_rerun' 'node' @("$R/verify.mjs") "$R/verify_j.log"
"ALLDONE" | Out-File -FilePath $sum -Append -Encoding utf8
