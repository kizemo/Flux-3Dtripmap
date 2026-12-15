$ErrorActionPreference = 'Continue'
$R = 'G:/SH_tripmap/build'
$jobs = @(
  @{ n = 'lod';     a = @("$R/_probe_road_lod.mjs");           log = "$R/_probe_road_lod.log" },
  @{ n = 'render';  a = @("$R/_probe_road_render.mjs", '_g');  log = "$R/_probe_road_render_g.log" },
  @{ n = 'layers';  a = @("$R/verify_layers.mjs");             log = "$R/verify_layers_k.log" },
  @{ n = 'verify';  a = @("$R/verify.mjs");                    log = "$R/verify_h.log" },
  @{ n = 'iso';     a = @("$R/verify_iso.mjs");                log = "$R/verify_iso_i.log" },
  @{ n = 'basemap'; a = @("$R/verify_basemap.mjs");            log = "$R/verify_basemap_i.log" },
  @{ n = 'labels';  a = @("$R/verify_roadlabels.mjs");         log = "$R/verify_roadlabels_h.log" }
)
$sum = "$R/_gates_g_summary.txt"
"run started $(Get-Date -Format o)" | Out-File -FilePath $sum -Encoding utf8
foreach ($j in $jobs) {
  & node @($j.a) *> $j.log
  $code = $LASTEXITCODE
  $tail = (Get-Content $j.log -Tail 8) -join ' | '
  "$($j.n) EXIT=$code :: $tail" | Out-File -FilePath $sum -Append -Encoding utf8
}
"run finished $(Get-Date -Format o)" | Out-File -FilePath $sum -Append -Encoding utf8
