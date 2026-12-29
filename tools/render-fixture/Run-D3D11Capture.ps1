param(
    [ValidateSet('hidden', 'visible')][string]$Mode = 'hidden',
    [ValidateSet('full', 'minimal')][string]$CaptureMode = 'full',
    [ValidateSet('v1', 'v2')][string]$Metrics = 'v2',
    [ValidateRange(5, 60)][int]$Seconds = 15,
    [string]$FixturePath = '',
    [string]$ToolPath = '',
    [string]$OutputDirectory = ''
)
$ErrorActionPreference = 'Stop'
$workspace = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
if (-not $FixturePath) { $FixturePath = Join-Path $workspace 'artifacts/acceptance/d3d11-fixture-bin/D3D11Fixture.exe' }
if (-not $OutputDirectory) { $OutputDirectory = Join-Path $workspace "artifacts/acceptance/d3d11-$Mode-$CaptureMode-$([DateTime]::UtcNow.ToString('yyyyMMdd-HHmmss-fff'))" }
$null = New-Item -ItemType Directory -Path $OutputDirectory -Force
$OutputDirectory = (Resolve-Path $OutputDirectory).Path
$tool = if ($ToolPath) { (Resolve-Path -LiteralPath $ToolPath).Path } else { Join-Path $workspace 'tools/presentmon/PresentMon.exe' }
$toolHash = (Get-FileHash $tool -Algorithm SHA256).Hash
$versions = @{
    '364e5d98d4d134bd54dd25c22ed2ca2f4883f8bc3ed6502bee0c151e3436d30c' = '2.3.1'
    'b2a706bc6ad475749e3b7e3409263aa1e6906d45bdcf993f6dbc0f660188f1af' = '2.6.0'
}
if (-not $versions.ContainsKey($toolHash)) { throw 'Unexpected PresentMon binary' }
$session = "TN-D3D11-$([Guid]::NewGuid().ToString('N'))"
$fixture = $null
$collector = $null
$stopper = $null
$metadata = [ordered]@{ fixture_not_game = $true; started_at = [DateTime]::UtcNow.ToString('o'); output_directory = $OutputDirectory }
try {
    $fixtureLog = Join-Path $OutputDirectory 'renderer.jsonl'
    # 工具和控制台隐藏启动；visible 仅让渲染器自身显示无激活测试窗口。
    $fixture = Start-Process -FilePath $FixturePath -ArgumentList @(('"' + $fixtureLog + '"'), ($Seconds + 12), $Mode) -WindowStyle Hidden -PassThru
    Start-Sleep -Milliseconds 1500
    $csv = Join-Path $OutputDirectory 'raw.csv'
    $arguments = @('--process_id', $fixture.Id, '--output_file', ('"' + $csv + '"'), '--session_name', $session,
        '--delay', '2', '--timed', $Seconds, '--terminate_after_timed', '--terminate_on_proc_exit',
        '--no_console_stats', "--${Metrics}_metrics", '--qpc_time_ms', '--no_track_input')
    if ($CaptureMode -eq 'full') { $arguments += '--track_frame_type' }
    else { $arguments += @('--no_track_display', '--no_track_gpu') }
    $metadata = [ordered]@{ fixture_not_game = $true; tool_path = $tool; tool_sha256 = $toolHash; tool_version = $versions[$toolHash]; fixture_pid = $fixture.Id; fixture_session_id = $fixture.SessionId;
        mode = $Mode; capture_mode = $CaptureMode; metrics = $Metrics; collector_session_name = $session; arguments = $arguments;
        started_at = [DateTime]::UtcNow.ToString('o'); output_directory = $OutputDirectory }
    $collector = Start-Process -FilePath $tool -ArgumentList $arguments -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $OutputDirectory 'presentmon.stdout.log') -RedirectStandardError (Join-Path $OutputDirectory 'presentmon.stderr.log')
    $metadata.collector_pid = $collector.Id
    $metadata.collector_session_id = $collector.SessionId
    if (-not $collector.WaitForExit(($Seconds + 15) * 1000)) { throw 'Owned PresentMon timed out' }
    $collector.Refresh()
    $metadata.collector_exit_code = $collector.ExitCode
    $metadata.csv_exists = Test-Path -LiteralPath $csv
    if ($metadata.csv_exists) {
        $metadata.csv_bytes = (Get-Item -LiteralPath $csv).Length
        $metadata.csv_rows = @(Import-Csv -LiteralPath $csv).Count
        $metadata.csv_sha256 = (Get-FileHash -LiteralPath $csv -Algorithm SHA256).Hash
    }
    $metadata.capture_status = if ($metadata.collector_exit_code -ne 0) { 'collector_failed' }
        elseif (-not $metadata.csv_exists) { 'no_csv' }
        elseif ($metadata.csv_rows -le 0) { 'empty_csv' }
        else { 'csv_captured' }
    if (-not $fixture.WaitForExit(($Seconds + 15) * 1000)) { throw 'Owned fixture timed out' }
    $fixture.Refresh()
    $metadata.fixture_exit_code = $fixture.ExitCode
    $metadata.renderer = @(Get-Content -LiteralPath $fixtureLog | ForEach-Object { $_ | ConvertFrom-Json })
    $metadata | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath (Join-Path $OutputDirectory 'result.json') -Encoding utf8
    [pscustomobject]@{ output_directory = $OutputDirectory; fixture_pid = $fixture.Id;
        collector_exit_code = $metadata.collector_exit_code; csv_exists = $metadata.csv_exists;
        csv_rows = $metadata.csv_rows; final_renderer = $metadata.renderer[-1] } | ConvertTo-Json -Depth 6
    if ($metadata.capture_status -ne 'csv_captured') { throw "Capture did not produce evidence: $($metadata.capture_status)" }
} catch {
    $metadata.error = $_.Exception.Message
    $metadata.capture_status = if ($metadata.capture_status) { $metadata.capture_status } else { 'harness_failed' }
    if ($fixtureLog -and (Test-Path -LiteralPath $fixtureLog)) {
        $metadata.renderer = @(Get-Content -LiteralPath $fixtureLog | ForEach-Object { $_ | ConvertFrom-Json })
    }
    $metadata | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath (Join-Path $OutputDirectory 'result.json') -Encoding utf8
    throw
} finally {
    if ($collector -and -not $collector.HasExited) {
        # 仅终止本脚本创建的独立 ETW session，不触碰其他采集器。
        $stopper = Start-Process -FilePath $tool -ArgumentList @('--terminate_existing_session', '--session_name', $session) -WindowStyle Hidden -PassThru
        if (-not $stopper.WaitForExit(5000)) { $stopper.Kill() }
        if (-not $collector.WaitForExit(5000)) { $collector.Kill() }
    }
    if ($fixture -and -not $fixture.HasExited) { $fixture.Kill() }
}
