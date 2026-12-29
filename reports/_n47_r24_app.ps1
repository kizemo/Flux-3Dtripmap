# N47 round24 APP 装机实测驱动（安装版 + 便携版）
# WebView2 调试参数注入（上一轮踩坑点）：
#   正确形态 = 注册表【键】...\Edge\WebView2\AdditionalBrowserArguments + 【值名】= exe 名（tripmap.exe）
#   错误形态 = 键 ...\Edge\WebView2 + 值名 AdditionalBrowserArguments/tripmap.exe（注入不生效）
#   环境变量 WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS 在本机 WebView2 Runtime 159.0.4402.78 上实测不生效
# 流程：挂 HKCU+HKLM 策略 -> 静默安装 Setup -> 解压便携 zip -> 两种形态各跑 reports\n47_apptest.mjs
#       -> 卸载验证 -> 按原样还原策略
# 用法：powershell -NoProfile -ExecutionPolicy Bypass -File reports\_n47_r24_app.ps1
$ErrorActionPreference = 'Continue'
$root = 'F:\soft\00selfmade\Flux_3Dtripmap'
$base = Join-Path $root 'reports\_n47_apptest'
$logDir = Join-Path $root 'reports\_n47_r24'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$args = '--remote-debugging-port=9333'
$valueName = 'tripmap.exe'
$hklmKey = 'HKLM:\Software\Policies\Microsoft\Edge\WebView2\AdditionalBrowserArguments'
$hcuKey = 'HKCU:\Software\Policies\Microsoft\Edge\WebView2\AdditionalBrowserArguments'
$hklmHad = $false
$hklmOld = ''
$hcuHad = $false
$hcuOld = ''

function Log($m) { Write-Output ("[{0}] {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $m) }

try {
    # ---- STEP1 挂调试策略（先记录原值，测完还原）----
    New-Item -ItemType Directory -Force -Path $hklmKey | Out-Null
    New-Item -ItemType Directory -Force -Path $hcuKey | Out-Null
    try { $o = Get-ItemProperty -Path $hklmKey -Name $valueName -ErrorAction Stop; $hklmHad = $true; $hklmOld = $o.$valueName } catch {}
    try { $o = Get-ItemProperty -Path $hcuKey -Name $valueName -ErrorAction Stop; $hcuHad = $true; $hcuOld = $o.$valueName } catch {}
    New-ItemProperty -Path $hklmKey -Name $valueName -Value $args -PropertyType String -Force | Out-Null
    New-ItemProperty -Path $hcuKey -Name $valueName -Value $args -PropertyType String -Force | Out-Null
    Log "STEP1 policy mounted: HKLM+HKCU WebView2\AdditionalBrowserArguments[$valueName] = $args (hklmHad=$hklmHad hcuHad=$hcuHad)"

    # ---- STEP2 清理上次残留 ----
    foreach ($d in @('installed', 'portable', 'ud_installed', 'ud_portable', 'ud_installed_selftest', 'ud_portable_selftest')) {
        $p = Join-Path $base $d
        if (Test-Path $p) { Remove-Item -Recurse -Force $p }
    }
    Get-CimInstance Win32_Process -Filter "Name='msedgewebview2.exe'" | Where-Object { $_.CommandLine -like '*_n47_apptest*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Get-CimInstance Win32_Process -Filter "Name='tripmap.exe'" | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Log 'STEP2 previous test dirs cleaned + stale app/webview test processes killed'

    # ---- STEP3 静默安装 ----
    $inst = Join-Path $base 'installed'
    $setup = Join-Path $root 'app\Flux-3Dtripmap-Setup-1.0.0.0.exe'
    Log "STEP3 silent install Setup -> $inst"
    $pi = Start-Process -FilePath $setup -ArgumentList @('/S', "/D=$inst") -PassThru -Wait
    Log ("installer exit=" + $pi.ExitCode)
    if (-not (Test-Path (Join-Path $inst 'tripmap.exe'))) {
        Log 'INSTALL FAILED: tripmap.exe missing'
        exit 2
    }
    Log ('installed tree: ' + ((Get-ChildItem $inst | ForEach-Object { $_.Name }) -join ', '))

    # ---- STEP4 解压便携版 ----
    $port2 = Join-Path $base 'portable'
    Log "STEP4 extract portable zip -> $port2"
    Expand-Archive -Path (Join-Path $root 'app\Flux-3Dtripmap-Portable-1.0.0.0.zip') -DestinationPath $port2 -Force
    if (-not (Test-Path (Join-Path $port2 'tripmap.exe'))) {
        Log 'EXTRACT FAILED: tripmap.exe missing'
        exit 3
    }
    Log ('portable tree: ' + ((Get-ChildItem $port2 | ForEach-Object { $_.Name }) -join ', '))

    # ---- STEP5/6 两种形态各跑探针 ----
    Log 'STEP5 node reports\n47_apptest.mjs installed'
    & node (Join-Path $root 'reports\n47_apptest.mjs') installed 2>&1 | Tee-Object -FilePath (Join-Path $logDir 'installed.log')
    $rcInst = $LASTEXITCODE
    Log "installed rc=$rcInst"
    Start-Sleep -Seconds 3

    Log 'STEP6 node reports\n47_apptest.mjs portable'
    & node (Join-Path $root 'reports\n47_apptest.mjs') portable 2>&1 | Tee-Object -FilePath (Join-Path $logDir 'portable.log')
    $rcPort = $LASTEXITCODE
    Log "portable rc=$rcPort"
    Start-Sleep -Seconds 3

    # ---- STEP7 卸载验证 ----
    Log 'STEP7 uninstall check (installed\uninstall.exe /S)'
    $un = Join-Path $inst 'uninstall.exe'
    if (Test-Path $un) {
        $pu = Start-Process -FilePath $un -ArgumentList '/S' -PassThru -Wait
        Log ("uninstaller exit=" + $pu.ExitCode)
    } else {
        Log 'uninstaller missing'
    }
    Start-Sleep -Seconds 2
    Log ('after uninstall: dirExists=' + (Test-Path $inst) + ' regApp=' + (Test-Path 'HKCU:\Software\Flux-3Dtripmap') + ' regUninstall=' + (Test-Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Flux-3Dtripmap'))
    $sm = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\China 3D Travel Map'
    Log ('start menu dir exists=' + (Test-Path $sm))

    Log "RESULT installed_rc=$rcInst portable_rc=$rcPort"
    if ($rcInst -ne 0 -or $rcPort -ne 0) { exit 1 }
    exit 0
} finally {
    try {
        if ($hklmHad) {
            New-ItemProperty -Path $hklmKey -Name $valueName -Value $hklmOld -PropertyType String -Force | Out-Null
            Log 'HKLM policy restored to previous value'
        } else {
            Remove-ItemProperty -Path $hklmKey -Name $valueName -ErrorAction SilentlyContinue
            Log 'HKLM policy value removed (restored to absent)'
        }
    } catch { Log ('HKLM policy cleanup failed: ' + $_.Exception.Message) }
    try {
        if ($hcuHad) {
            New-ItemProperty -Path $hcuKey -Name $valueName -Value $hcuOld -PropertyType String -Force | Out-Null
            Log 'HKCU policy restored to previous value'
        } else {
            Remove-ItemProperty -Path $hcuKey -Name $valueName -ErrorAction SilentlyContinue
            Log 'HKCU policy value removed (restored to absent)'
        }
    } catch { Log ('HKCU policy cleanup failed: ' + $_.Exception.Message) }
}
