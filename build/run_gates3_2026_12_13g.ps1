$ErrorActionPreference = 'Continue'
$R = 'G:/SH_tripmap/build'
$sum = "$R/_gates3_g_summary.txt"
"run started $(Get-Date -Format o)" | Out-File -FilePath $sum -Encoding utf8

# wait for batch 2 to finish so two software-GL pages do not fight for CPU
$deadline = (Get-Date).AddSeconds(1200)
while ((Get-Date) -lt $deadline) {
  $s = Get-Content "$R/_gates2_g_summary.txt" -Raw -ErrorAction SilentlyContinue
  if ($s -match '(?m)^labels EXIT=') { break }
  Start-Sleep -Seconds 15
}
"wait_done $(Get-Date -Format o)" | Out-File -FilePath $sum -Append -Encoding utf8

function Step($name, $exe, $argList, $log) {
  & $exe @argList *> $log
  $code = $LASTEXITCODE
  $tail = (Get-Content $log -Tail 14) -join ' | '
  "$name EXIT=$code :: $tail" | Out-File -FilePath $sum -Append -Encoding utf8
}

Step 'lod'    'node' @("$R/_probe_road_lod.mjs")    "$R/_probe_road_lod_h.log"
Step 'render' 'node' @("$R/_probe_road_render.mjs") "$R/_probe_road_render_h.log"
"ALLDONE" | Out-File -FilePath $sum -Append -Encoding utf8
