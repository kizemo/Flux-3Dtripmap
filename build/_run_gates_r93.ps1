# 2026-12-18g: r93 收口验收链（与 _run_gates_r92.ps1 同构，日志另存 gates_r93）
# r93 新增第 1 步 _probe_r93：需求1 景区简称保留「保护区」+ 需求2 图层面板文案精简 + 需求3 默认「俯视 + 全景」（16 步）
# 判据读法：看日志正文里的 PASS/FAIL 计数，不看 exit code（探针失败时 exit 1）。
$ErrorActionPreference = 'Continue'
$R = 'G:\SH_tripmap\build'
$sum = Join-Path $R '_gates_r93_summary.txt'
$logdir = Join-Path $R 'logs\gates_r93'
New-Item -ItemType Directory -Force -Path $logdir | Out-Null
"run started $(Get-Date -Format o)" | Out-File -FilePath $sum -Encoding utf8

function Step($name, $exe, $argList, $log) {
  & $exe @argList 2>&1 | Out-File -FilePath $log -Encoding utf8
  $code = $LASTEXITCODE
  $tail = (Get-Content $log -Tail 20 -Encoding utf8) -join ' | '
  "$name EXIT=$code :: $tail" | Out-File -FilePath $sum -Append -Encoding utf8
}

Step '_probe_r93'            'node'   @("$R\_probe_r93.mjs")            "$logdir\_probe_r93.log"
Step '_probe_r92'            'node'   @("$R\_probe_r92.mjs")            "$logdir\_probe_r92.log"
Step '_probe_r91'            'node'   @("$R\_probe_r91.mjs")            "$logdir\_probe_r91.log"
Step '_probe_r90'            'node'   @("$R\_probe_r90.mjs")            "$logdir\_probe_r90.log"
Step '_probe_r89'            'node'   @("$R\_probe_r89.mjs")            "$logdir\_probe_r89.log"
Step 'probe_water_topdown'   'node'   @("$R\_probe_water_topdown.mjs") "$logdir\_probe_water_topdown.log"
Step 'verify_iso'            'node'   @("$R\verify_iso.mjs")            "$logdir\verify_iso.log"
Step 'verify_layers'         'node'   @("$R\verify_layers.mjs")         "$logdir\verify_layers.log"
Step '_probe_mask_south'     'node'   @("$R\_probe_mask_south.mjs")     "$logdir\_probe_mask_south.log"
Step '_probe_road_lod'       'node'   @("$R\_probe_road_lod.mjs")       "$logdir\_probe_road_lod.log"
Step '_probe_r80_ui'         'node'   @("$R\_probe_r80_ui.mjs")        "$logdir\_probe_r80_ui.log"
Step '_probe_r85_ui'         'node'   @("$R\_probe_r85_ui.mjs")         "$logdir\_probe_r85_ui.log"
Step '_probe_r87_fold'       'node'   @("$R\_probe_r87_fold.mjs")       "$logdir\_probe_r87_fold.log"
Step 'verify_basemap'        'node'   @("$R\verify_basemap.mjs")        "$logdir\verify_basemap.log"
Step 'verify_roadlabels'     'node'   @("$R\verify_roadlabels.mjs")     "$logdir\verify_roadlabels.log"
Step '_gate_r86_south'       'python' @("$R\_gate_r86_south.py")        "$logdir\_gate_r86_south.log"

'ALLDONE' | Out-File -FilePath $sum -Append -Encoding utf8
"ALLDONE $(Get-Date -Format o)" | Out-File -FilePath $sum -Append -Encoding utf8
