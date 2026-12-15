$ErrorActionPreference = 'Continue'
$R = 'G:/SH_tripmap/build'
$sum = "$R/_gates2_g_summary.txt"
"run started $(Get-Date -Format o)" | Out-File -FilePath $sum -Encoding utf8
function Step($n, $exe, $argList, $log) {
  & $exe @argList *> $log
  $code = $LASTEXITCODE
  $tail = (Get-Content $log -Tail 10) -join ' | '
  "$n EXIT=$code :: $tail" | Out-File -FilePath $sum -Append -Encoding utf8
}
# 解码器修正后重渲染「无路无字」底图（多边形内环此前被搬到瓦片角上），再重建 HTML
Step 'cleanbase' 'python' @("$R/make_cleanbase.py") "$R/make_cleanbase_g.log"
Step 'buildhtml' 'python' @("$R/build_html.py") "$R/build_html_g2.log"
Step 'lod' 'node' @("$R/_probe_road_lod.mjs") "$R/_probe_road_lod.log"
Step 'layers' 'node' @("$R/verify_layers.mjs") "$R/verify_layers_m.log"
Step 'verify' 'node' @("$R/verify.mjs") "$R/verify_i.log"
Step 'iso' 'node' @("$R/verify_iso.mjs") "$R/verify_iso_j.log"
Step 'basemap' 'node' @("$R/verify_basemap.mjs") "$R/verify_basemap_j.log"
Step 'labels' 'node' @("$R/verify_roadlabels.mjs") "$R/verify_roadlabels_i.log"
"run finished $(Get-Date -Format o)" | Out-File -FilePath $sum -Append -Encoding utf8
