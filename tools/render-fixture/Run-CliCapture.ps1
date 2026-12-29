param([string]$CliPath = '', [switch]$FullComparison)
$ErrorActionPreference = 'Stop'
$workspace = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
if (-not $CliPath) { $CliPath = Join-Path $workspace 'src-tauri/target/debug/tn-cli.exe' }
$build = (& $CliPath --build-info | ConvertFrom-Json)
if (-not $build.debug -or -not $build.data_override_supported) { throw 'Only isolated debug CLI is allowed' }
$run = Join-Path $workspace "artifacts/acceptance/cli-capture-$([DateTime]::UtcNow.ToString('yyyyMMdd-HHmmss-fff'))"
$null = New-Item -ItemType Directory -Path (Join-Path $run 'fixture/NarakaBladepoint_Data') -Force
$exe = Join-Path $run 'fixture/NarakaBladepoint.exe'
Copy-Item -LiteralPath (Join-Path $workspace 'artifacts/acceptance/d3d11-fixture-bin/D3D11Fixture.exe') -Destination $exe
$quality = Join-Path $run 'fixture/NarakaBladepoint_Data/QualitySettingsData.txt'
[IO.File]::WriteAllText($quality, '{"fixture_not_game":true,"l22SystemQualitySetting":{"resolutionWidth":640,"resolutionHeight":360,"reflexMode":1,"vSync":false},"l22GraphicQualityLevel":{}}')
$oldData = $env:TN_PERFORMANCE_DATA_DIR
$env:TN_PERFORMANCE_DATA_DIR = Join-Path $run 'data'
$results = [System.Collections.Generic.List[object]]::new()
$fixture = $null
$controller = $null
try {
    $modes = @('application')
    if ($FullComparison) { $modes += 'full' }
    foreach ($mode in $modes) {
        $log = Join-Path $run "renderer-$mode.jsonl"
        $fixture = Start-Process -FilePath $exe -ArgumentList @(('"' + $log + '"'), '60', 'visible') -WindowStyle Hidden -PassThru
        Start-Sleep -Milliseconds 1000
        $output = & $CliPath capture run --pid $fixture.Id --preset baseline --seconds 30 --warmup 2 --collection-mode $mode --label "fixture-$mode" --scenario 'controlled-D3D11-not-game' --config-path $quality --tool-path (Join-Path $workspace 'tools/presentmon/PresentMon.exe') 2> (Join-Path $run "$mode.stderr.jsonl")
        $code = $LASTEXITCODE
        $output | Set-Content -LiteralPath (Join-Path $run "$mode.result.json") -Encoding utf8
        $parsed = $output | ConvertFrom-Json
        $results.Add([ordered]@{ case = $mode; exit_code = $code; ok = $parsed.ok; result = $parsed; fixture_pid = $fixture.Id; fixture_not_game = $true })
        if (-not $fixture.HasExited) { $fixture.Kill(); $fixture.WaitForExit() }
        $fixture.Dispose(); $fixture = $null
        if ($mode -eq 'application' -and ($code -ne 0 -or -not $parsed.data.restored -or $parsed.data.benchmark.analysis.valid_frames -lt 120)) { throw 'Application capture did not pass actual backend acceptance' }
        $status = & $CliPath status | ConvertFrom-Json
        if ($status.data.session.state -ne 'idle') { throw 'Session was not restored' }
    }
    $fixture = Start-Process -FilePath $exe -ArgumentList @(('"' + (Join-Path $run 'renderer-cancel.jsonl') + '"'), '60', 'visible') -WindowStyle Hidden -PassThru
    $controller = Start-Process -FilePath $CliPath -ArgumentList @('capture','run','--pid',$fixture.Id,'--preset','priority_above_normal','--seconds','30','--warmup','10','--collection-mode','application','--label','fixture-cancel','--scenario','controlled-D3D11-not-game','--config-path',('"'+$quality+'"')) -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $run 'cancel.result.json') -RedirectStandardError (Join-Path $run 'cancel.stderr.jsonl')
    $deadline = [DateTime]::UtcNow.AddSeconds(15)
    do {
        Start-Sleep -Milliseconds 200
        $controlFile = Join-Path $env:TN_PERFORMANCE_DATA_DIR 'cli-control.json'
        if (Test-Path -LiteralPath $controlFile) { $snapshot = Get-Content -LiteralPath $controlFile -Raw | ConvertFrom-Json }
    } until (($snapshot.owner_pid -eq $controller.Id -and $snapshot.capture.state -eq 'warming_up') -or $controller.HasExited -or [DateTime]::UtcNow -gt $deadline)
    if ($snapshot.owner_pid -ne $controller.Id -or $snapshot.capture.state -ne 'warming_up') { throw 'Cancel case did not reach real warmup' }
    $cancel = & $CliPath capture cancel --id $snapshot.run_id | ConvertFrom-Json
    if (-not $cancel.data.cancel_requested) { throw 'Cancellation was not queued' }
    if (-not $controller.WaitForExit(20000)) { throw 'Cancellation timed out' }
    $controller.Refresh()
    $final = Get-Content -LiteralPath (Join-Path $run 'cancel.result.json') -Raw | ConvertFrom-Json
    if ($controller.ExitCode -ne 130 -or -not $final.data.cancelled -or -not $final.data.restored -or $final.data.capture.state -ne 'cancelled') { throw 'Cancellation or restoration did not finish' }
    $results.Add([ordered]@{ case = 'cancel_during_warmup'; exit_code = $controller.ExitCode; result = $final; fixture_not_game = $true })
    [ordered]@{ fixture_not_game = $true; build = $build; root = $run; cases = $results } | ConvertTo-Json -Depth 30 | Set-Content -LiteralPath (Join-Path $run 'report.json') -Encoding utf8
    [ordered]@{ passed = $true; directory = $run; modes = $modes; cancellation = 'passed' } | ConvertTo-Json
} finally {
    if ($controller -and -not $controller.HasExited) { $controller.Kill(); $controller.WaitForExit() }
    # Only the owned fixture may be terminated. Recovery sees its exit and cleans its journal.
    if ($fixture -and -not $fixture.HasExited) { $fixture.Kill(); $fixture.WaitForExit() }
    & $CliPath session recover > (Join-Path $run 'final-recovery.json')
    $env:TN_PERFORMANCE_DATA_DIR = $oldData
}
