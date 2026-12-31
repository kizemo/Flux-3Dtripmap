$ErrorActionPreference = 'Continue'
Set-Location F:\soft\00selfmade\Flux_3Dtripmap
$log = 'reports\_n47_gates.log'
"=== N47 GATES $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ===" | Out-File -FilePath $log -Encoding utf8
function Run($exe, [string[]]$a) {
  $cmd = "$exe $($a -join ' ')"
  "----- $cmd -----" | Out-File -FilePath $log -Append -Encoding utf8
  $out = & $exe @a 2>&1 | Out-String
  $out | Out-File -FilePath $log -Append -Encoding utf8
  $code = $LASTEXITCODE
  "EXIT=$code" | Out-File -FilePath $log -Append -Encoding utf8
  "$cmd => EXIT=$code" | Out-File -FilePath $log -Append -Encoding utf8
  Write-Output "$cmd => EXIT=$code"
}
Run 'py' @('-3', '-X', 'utf8', 'shared\build.py', 'cn')
Run 'py' @('-3', '-X', 'utf8', 'shared\build.py', 'sh')
Run 'py' @('-3', '-X', 'utf8', 'shared\build.py', 'henan')
Run 'node' @('reports\n47_probe.mjs')
Run 'node' @('reports\n47_pixel_gate.mjs')
Run 'node' @('reports\n37_probe.mjs')
Run 'node' @('reports\n30_probe.mjs')
Run 'node' @('reports\n34_probe.mjs')
Run 'node' @('reports\n36_probe.mjs')
Run 'node' @('reports\n40_province_probe.mjs')
Run 'py' @('-3', '-X', 'utf8', 'reports\pack_app.py')
Run 'py' @('-3', '-X', 'utf8', 'reports\check_n44_app_package.py')
# N48 round30 新增：窄屏 / 手机端排版门禁（多视口几何判据）
Run 'node' @('reports\n48_responsive_probe.mjs')
"=== DONE $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ===" | Out-File -FilePath $log -Append -Encoding utf8
