# 2026-12-18 expanded gate chain: wait for finalize (merge+rebuild) -> run the canonical 10 gates
$ErrorActionPreference = 'Continue'
$R = 'G:\SH_tripmap\build'
$sum = Join-Path $R '_gates_expanded_final_summary.txt'
$logdir = Join-Path $R 'logs\gates_expanded'
$finlog = Join-Path $R 'logs\finalize_expanded.log'
New-Item -ItemType Directory -Force -Path $logdir | Out-Null
"run started $(Get-Date -Format o)" | Out-File -FilePath $sum -Encoding utf8

# wait until the finalize chain (baseline restore -> merge -> rebuild html) is done
$deadline = (Get-Date).AddSeconds(5400)
while ((Get-Date) -lt $deadline) {
  $s = Get-Content $finlog -Raw -ErrorAction SilentlyContinue
  if ($s -match 'finalize done') { break }
  Start-Sleep -Seconds 15
}
"wait_done $(Get-Date -Format o)" | Out-File -FilePath $sum -Append -Encoding utf8

function Step($name, $exe, $argList, $log) {
  & $exe @argList *> $log
  $code = $LASTEXITCODE
  $tail = (Get-Content $log -Tail 14) -join ' | '
  "$name EXIT=$code :: $tail" | Out-File -FilePath $sum -Append -Encoding utf8
}

Step 'verify_iso'        'node'  @("$R\verify_iso.mjs")        "$logdir\verify_iso.log"
Step 'verify_layers'     'node'  @("$R\verify_layers.mjs")     "$logdir\verify_layers.log"
Step '_probe_mask_south' 'node'  @("$R\_probe_mask_south.mjs") "$logdir\_probe_mask_south.log"
Step '_probe_road_lod'   'node'  @("$R\_probe_road_lod.mjs")   "$logdir\_probe_road_lod.log"
Step '_probe_r80_ui'     'node'  @("$R\_probe_r80_ui.mjs")     "$logdir\_probe_r80_ui.log"
Step '_probe_r85_ui'     'node'  @("$R\_probe_r85_ui.mjs")     "$logdir\_probe_r85_ui.log"
Step '_probe_r87_fold'   'node'  @("$R\_probe_r87_fold.mjs")   "$logdir\_probe_r87_fold.log"
Step 'verify_basemap'    'node'  @("$R\verify_basemap.mjs")    "$logdir\verify_basemap.log"
Step 'verify_roadlabels' 'node'  @("$R\verify_roadlabels.mjs") "$logdir\verify_roadlabels.log"
Step '_gate_r86_south'   'python' @("$R\_gate_r86_south.py")   "$logdir\_gate_r86_south.log"

'ALLDONE' | Out-File -FilePath $sum -Append -Encoding utf8
"ALLDONE $(Get-Date -Format o)" | Out-File -FilePath $sum -Append -Encoding utf8
