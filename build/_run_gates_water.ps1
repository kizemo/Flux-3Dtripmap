# 2026-12-18b: 水系标注 + 俯视锁定 这一轮的验收链
# 先跑新探针（判据 A1-A5b / B1-B4b），再跑既有 10 条门禁，最后写 ALLDONE。
# 注意：探针与 _probe_r80_ui / _probe_r85_ui 即使失败也 exit 0，
# 汇总必须读日志里的判据计数（n/n PASS / FAILS=），不能只看 EXIT 码。
$ErrorActionPreference = 'Continue'
$R = 'G:\SH_tripmap\build'
$sum = Join-Path $R '_gates_water_summary.txt'
$logdir = Join-Path $R 'logs\gates_water'
New-Item -ItemType Directory -Force -Path $logdir | Out-Null
"run started $(Get-Date -Format o)" | Out-File -FilePath $sum -Encoding utf8

function Step($name, $exe, $argList, $log) {
  & $exe @argList *> $log
  $code = $LASTEXITCODE
  $tail = (Get-Content $log -Tail 18) -join ' | '
  "$name EXIT=$code :: $tail" | Out-File -FilePath $sum -Append -Encoding utf8
}

Step 'probe_water_topdown' 'node'   @("$R\_probe_water_topdown.mjs") "$logdir\_probe_water_topdown.log"
Step 'verify_iso'          'node'   @("$R\verify_iso.mjs")             "$logdir\verify_iso.log"
Step 'verify_layers'       'node'   @("$R\verify_layers.mjs")          "$logdir\verify_layers.log"
Step '_probe_mask_south'   'node'   @("$R\_probe_mask_south.mjs")      "$logdir\_probe_mask_south.log"
Step '_probe_road_lod'     'node'   @("$R\_probe_road_lod.mjs")        "$logdir\_probe_road_lod.log"
Step '_probe_r80_ui'       'node'   @("$R\_probe_r80_ui.mjs")          "$logdir\_probe_r80_ui.log"
Step '_probe_r85_ui'       'node'   @("$R\_probe_r85_ui.mjs")          "$logdir\_probe_r85_ui.log"
Step '_probe_r87_fold'     'node'   @("$R\_probe_r87_fold.mjs")        "$logdir\_probe_r87_fold.log"
Step 'verify_basemap'      'node'   @("$R\verify_basemap.mjs")         "$logdir\verify_basemap.log"
Step 'verify_roadlabels'   'node'   @("$R\verify_roadlabels.mjs")      "$logdir\verify_roadlabels.log"
Step '_gate_r86_south'     'python' @("$R\_gate_r86_south.py")         "$logdir\_gate_r86_south.log"

'ALLDONE' | Out-File -FilePath $sum -Append -Encoding utf8
"ALLDONE $(Get-Date -Format o)" | Out-File -FilePath $sum -Append -Encoding utf8
