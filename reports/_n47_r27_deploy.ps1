# N47 round27 deploy: step-by-step upload of dist/ to aiec.fun /tripmap/
# Step-by-step is REQUIRED: dist/base_n34/ is a leftover test dir that contains an
# index.html, and a full (no-flag) deploy would upload it as if it were a region.
# Output is streamed line-by-line into the log so progress is visible while a step runs.
$ErrorActionPreference = 'Stop'
$root = 'F:\soft\00selfmade\Flux_3Dtripmap'
$log = Join-Path $root 'reports\_n47_r27_deploy.log'
$deploy = Join-Path $root 'build\deploy_aiec.py'

function Write-Log([string]$text) {
    $text | Out-File -FilePath $log -Encoding utf8 -Append
}

Write-Log ("=== N47 round27 deploy start " + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + " ===")

function Run-Step([string]$name, [string[]]$stepArgs) {
    Write-Log ("--- STEP " + $name + " : deploy_aiec.py " + ($stepArgs -join ' ') + " ---")
    & py -3 -X utf8 $deploy @stepArgs 2>&1 | ForEach-Object { Write-Log ([string]$_) }
    $code = $LASTEXITCODE
    Write-Log ("--- STEP " + $name + " EXIT=" + $code + " ---")
    if ($code -ne 0) {
        Write-Log ("=== DEPLOY ABORTED at step " + $name + " ===")
        exit $code
    }
}

Run-Step 'index' @('--index')
Run-Step 'cn' @('--region', 'cn')
Run-Step 'sh' @('--region', 'sh')
Run-Step 'henan' @('--region', 'henan')

Write-Log ("=== DEPLOY ALL OK " + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + " ===")
exit 0
