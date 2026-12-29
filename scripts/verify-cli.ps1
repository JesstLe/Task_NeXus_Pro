#requires -Version 7.0
param(
    [Parameter(Mandatory = $true)][string]$CliPath,
    [string]$FixturePath = '',
    [string]$QualitySource = 'D:\Games\yjwj\Naraka\program\NarakaBladepoint_Data\QualitySettingsData.txt',
    [string]$OutputDirectory = ''
)

# 仅使用本脚本复制并持有句柄的非游戏渲染 fixture；不启动真实游戏、不改安装目录。
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$workspace = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$acceptanceRoot = [IO.Path]::GetFullPath((Join-Path $workspace 'artifacts\acceptance'))
if (-not $FixturePath) { $FixturePath = Join-Path $acceptanceRoot 'd3d11-fixture-bin\D3D11Fixture.exe' }
$CliPath = (Resolve-Path -LiteralPath $CliPath).Path
$FixturePath = (Resolve-Path -LiteralPath $FixturePath).Path
$QualitySource = (Resolve-Path -LiteralPath $QualitySource).Path
if (-not $OutputDirectory) {
    $OutputDirectory = Join-Path $acceptanceRoot ("cli-{0}-{1}" -f [DateTime]::UtcNow.ToString('yyyyMMdd-HHmmss'), [Guid]::NewGuid().ToString('N'))
}
$runRoot = [IO.Path]::GetFullPath($OutputDirectory)
if (-not $runRoot.StartsWith($acceptanceRoot + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
    throw '输出目录必须是仓库 artifacts/acceptance 下的独立子目录'
}
if (Test-Path -LiteralPath $runRoot) { throw '验收输出目录已经存在；请选择新目录以保留旧证据' }
if (@(Get-Process -Name Naraka, NarakaBladepoint -ErrorAction SilentlyContinue).Count -gt 0) {
    throw '发现已运行的 Naraka/NarakaBladepoint 进程；本脚本不接管或终止它们，请先退出后再验收'
}
$sourceHash = (Get-FileHash -LiteralPath $QualitySource -Algorithm SHA256).Hash.ToLowerInvariant()
$fixtureHash = (Get-FileHash -LiteralPath $FixturePath -Algorithm SHA256).Hash.ToLowerInvariant()
$null = New-Item -ItemType Directory -Path $runRoot
$dataRoot = Join-Path $runRoot 'isolated-data'
$logRoot = Join-Path $runRoot 'commands'
$fixtureRoot = Join-Path $runRoot 'fixture'
$null = New-Item -ItemType Directory -Path $dataRoot, $logRoot, $fixtureRoot
$script:sequence = 0
$script:cases = [Collections.Generic.List[object]]::new()
$script:children = [Collections.Generic.List[object]]::new()
$script:report = [ordered]@{
    status = 'in_progress'; scope = 'owned_fixture_cli_not_game'; game_started = $false
    game_acceptance = 'not_run'; etw_capture = 'not_run_separate_acceptance'
    performance_benefit = 'not_measured'; synthetic_csv = $true
    started_at = [DateTime]::UtcNow.ToString('o'); run_directory = $runRoot
    isolated_data_directory = $dataRoot; cli_path = $CliPath
    cli_sha256 = (Get-FileHash -LiteralPath $CliPath -Algorithm SHA256).Hash.ToLowerInvariant()
    fixture_source = $FixturePath; fixture_sha256 = $fixtureHash
    quality_source = $QualitySource; quality_source_sha256 = $sourceHash
    cases = @(); error = $null; cleanup = @()
}
$utf8 = [Text.UTF8Encoding]::new($false)
function Write-JsonFile([string]$Path, $Value) {
    [IO.File]::WriteAllText($Path, ($Value | ConvertTo-Json -Depth 30), $utf8)
}
function Save-Report {
    $script:report.cases = @($script:cases.ToArray())
    Write-JsonFile (Join-Path $runRoot 'report.json') $script:report
}
function Require([bool]$Condition, [string]$Message) {
    if (-not $Condition) { throw $Message }
}
function Record-Case([string]$Name, $Evidence, [string]$Status = 'passed') {
    $script:cases.Add([ordered]@{ name = $Name; status = $Status; evidence = $Evidence })
    Save-Report
    Write-Host "$Status $Name"
}
function Start-Cli([string]$Name, [string[]]$CommandArgs) {
    $script:sequence++
    $prefix = Join-Path $logRoot ('{0:d3}-{1}' -f $script:sequence, ($Name -replace '[^A-Za-z0-9_-]', '_'))
    $info = [Diagnostics.ProcessStartInfo]::new()
    $info.FileName = $CliPath
    $info.WorkingDirectory = $workspace
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.WindowStyle = [Diagnostics.ProcessWindowStyle]::Hidden
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $info.StandardOutputEncoding = $utf8
    $info.StandardErrorEncoding = $utf8
    # 隔离变量只传给子进程，不污染调用者 shell，不能退回正常 AppData。
    $info.Environment['TN_PERFORMANCE_DATA_DIR'] = $dataRoot
    foreach ($argument in $CommandArgs) { $info.ArgumentList.Add($argument) }
    $process = [Diagnostics.Process]::Start($info)
    $null = $process.Handle
    $item = [pscustomobject]@{
        Process = $process; Args = $CommandArgs; Prefix = $prefix
        OutTask = $process.StandardOutput.ReadToEndAsync(); ErrTask = $process.StandardError.ReadToEndAsync()
        Finished = $false; Result = $null
    }
    $script:children.Add($item)
    return $item
}
function Complete-Cli($Item, [int]$TimeoutSeconds = 20, [switch]$AllowNonJson) {
    if ($Item.Finished) { return $Item.Result }
    if (-not $Item.Process.WaitForExit($TimeoutSeconds * 1000)) {
        throw "CLI 超时，保留子进程供 finally 请求取消：$($Item.Args -join ' ')"
    }
    $stdout = $Item.OutTask.GetAwaiter().GetResult()
    $stderr = $Item.ErrTask.GetAwaiter().GetResult()
    [IO.File]::WriteAllText($Item.Prefix + '.stdout.json', $stdout, $utf8)
    [IO.File]::WriteAllText($Item.Prefix + '.stderr.log', $stderr, $utf8)
    $parsed = $null
    try { $parsed = $stdout | ConvertFrom-Json -AsHashtable } catch {
        if (-not $AllowNonJson) { throw "CLI stdout 不是 JSON：$($Item.Prefix)，退出码 $($Item.Process.ExitCode)" }
    }
    $Item.Result = [pscustomobject]@{ ExitCode = $Item.Process.ExitCode; Json = $parsed; Stdout = $stdout; Stderr = $stderr; Prefix = $Item.Prefix }
    $Item.Finished = $true
    Write-JsonFile ($Item.Prefix + '.invocation.json') @{ arguments = $Item.Args; exit_code = $Item.Result.ExitCode; fixture_only = $true }
    return $Item.Result
}
function Invoke-Cli([string]$Name, [string[]]$CommandArgs, [int]$ExpectedCode = 0) {
    $result = Complete-Cli (Start-Cli $Name $CommandArgs)
    Require ($result.ExitCode -eq $ExpectedCode) "退出码不符：$Name，实际 $($result.ExitCode)，预期 $ExpectedCode；$($result.Stdout)"
    if ($ExpectedCode -eq 0 -and $CommandArgs[0] -ne '--build-info') {
        Require ($result.Json.ok -eq $true) "$Name 没有返回 ok=true"
    } elseif ($ExpectedCode -ne 0) {
        Require ($result.Json.ok -eq $false) "$Name 没有返回 ok=false"
    }
    return $result.Json
}
function Read-Control {
    $path = Join-Path $dataRoot 'cli-control.json'
    if (-not (Test-Path -LiteralPath $path)) { return $null }
    return Get-Content -LiteralPath $path -Raw | ConvertFrom-Json -AsHashtable
}
function Wait-RunReady($Item, [int]$TimeoutSeconds = 15) {
    $deadline = [DateTime]::UtcNow.AddSeconds($TimeoutSeconds)
    do {
        $control = Read-Control
        if ($control -and $control.owner_pid -eq $Item.Process.Id -and $control.state -eq 'running' -and $control.ContainsKey('session') -and $control.session.state -eq 'active') {
            return $control
        }
        if ($Item.Process.HasExited) { return $null }
        Start-Sleep -Milliseconds 100
    } while ([DateTime]::UtcNow -lt $deadline)
    throw 'CLI 未在期限内建立自有 fixture 会话'
}

# 仅从持有的自有 fixture 句柄读取内核状态，不靠 CLI 的 restored 字段判断恢复。
Add-Type -TypeDefinition @'
using System;
using System.ComponentModel;
using System.Runtime.InteropServices;
using System.Text;
public static class TnCliFixtureProbe {
    [StructLayout(LayoutKind.Sequential)] struct Ft { public uint Low, High; }
    [DllImport("kernel32.dll", SetLastError=true)] static extern bool GetProcessTimes(IntPtr h, out Ft c, out Ft e, out Ft k, out Ft u);
    [DllImport("kernel32.dll", SetLastError=true)] static extern uint GetPriorityClass(IntPtr h);
    [DllImport("kernel32.dll", SetLastError=true)] static extern bool GetProcessAffinityMask(IntPtr h, out UIntPtr p, out UIntPtr s);
    [DllImport("kernel32.dll", SetLastError=true)] static extern bool GetProcessDefaultCpuSets(IntPtr h, [Out] uint[] ids, uint count, out uint required);
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)] static extern bool QueryFullProcessImageName(IntPtr h, uint flags, StringBuilder b, ref uint size);
    [DllImport("kernel32.dll", SetLastError=true)] static extern uint WaitForSingleObject(IntPtr h, uint ms);
    public sealed class State { public string Path; public ulong Created; public uint Priority; public ulong Affinity; public uint[] CpuSets; }
    public static State Read(IntPtr h) {
        if (WaitForSingleObject(h,0)!=258) throw new InvalidOperationException("自有 fixture 已结束或不可核验");
        Ft c,e,k,u; if(!GetProcessTimes(h,out c,out e,out k,out u))throw new Win32Exception();
        uint priority=GetPriorityClass(h); if(priority==0)throw new Win32Exception();
        UIntPtr p,s; if(!GetProcessAffinityMask(h,out p,out s))throw new Win32Exception();
        var b=new StringBuilder(32768); uint length=32768;
        if(!QueryFullProcessImageName(h,0,b,ref length))throw new Win32Exception();
        uint required; bool first=GetProcessDefaultCpuSets(h,null,0,out required);
        if(!first && Marshal.GetLastWin32Error()!=122)throw new Win32Exception();
        uint[] values=new uint[required];
        if(required>0) {
            if(!GetProcessDefaultCpuSets(h,values,(uint)values.Length,out required))throw new Win32Exception();
            Array.Resize(ref values,(int)required);Array.Sort(values);
        }
        return new State {Path=b.ToString(), Created=((ulong)c.High<<32)|c.Low, Priority=priority, Affinity=p.ToUInt64(), CpuSets=values};
    }
}
'@
$fixture = $null
$baseline = $null
$script:failure = $null
Write-JsonFile (Join-Path $runRoot 'fixture-only.json') @{ scope = 'owned_fixture_not_game'; synthetic_benchmarks = $true }
Save-Report

function Read-FixtureState {
    Require ($null -ne $fixture) '自有 fixture 尚未创建'
    $state = [TnCliFixtureProbe]::Read($fixture.Handle)
    Require ([String]::Equals([IO.Path]::GetFullPath($state.Path), $fixtureExe, [StringComparison]::OrdinalIgnoreCase)) '进程句柄不是本次复制的 fixture'
    if ($null -ne $baseline) { Require ($state.Created -eq $baseline.Created) 'fixture 创建时间变化，拒绝继续' }
    return $state
}
function Assert-Restored([string]$SessionId) {
    $actual = Read-FixtureState
    Require ($actual.Priority -eq $baseline.Priority) '优先级未恢复真实原值'
    Require ($actual.Affinity -eq $baseline.Affinity) '硬亲和性发生未恢复修改'
    Require (($actual.CpuSets -join ',') -eq ($baseline.CpuSets -join ',')) '原始 CPU Set IDs 未恢复'
    Require (-not (Test-Path -LiteralPath (Join-Path $dataRoot 'active-session.json'))) '活动恢复记录仍存在'
    $archive = Get-Content -LiteralPath (Join-Path $dataRoot "session-$SessionId.json") -Raw | ConvertFrom-Json -AsHashtable
    Require ($archive.state -eq 'restored') '会话没有生成 restored 归档'
    return $actual
}

try {
    # 此命令必须在任何业务命令前执行；release 不能通过环境变量写入隔离目录。
    $build = Invoke-Cli 'build-info' @('--build-info')
    Require ($build.debug -eq $true -and $build.data_override_supported -eq $true) '必须使用明确支持隔离目录的 debug CLI，拒绝 release 构建'
    Record-Case 'debug_isolation_precondition' $build
    $initialStatus = Invoke-Cli 'status' @('status')
    Require (Test-Path -LiteralPath (Join-Path $dataRoot 'controller.lock')) 'CLI 没有在指定隔离目录创建控制器锁'
    Require ($initialStatus.data.session.state -eq 'idle') '新隔离目录不是 idle'
    Record-Case 'isolated_status_and_controller_path' @{ session = $initialStatus.data.session; data_directory = $dataRoot }

    $invalidCommands = @(
        @('session','run','--pid','0','--preset','baseline','--seconds','1'),
        @('session','run','--pid','42','--preset','baseline'),
        @('session','run','--pid','42','--preset','unknown','--seconds','1'),
        @('capture','run','--pid','42','--preset','baseline','--seconds','181','--label','synthetic','--scenario','fixture'),
        @('profile','backups','--unexpected','1')
    )
    foreach ($command in $invalidCommands) { $null = Invoke-Cli 'argument-error' $command 2 }
    Require (-not (Test-Path -LiteralPath (Join-Path $dataRoot 'cli-control.json'))) '参数错误不应建立运行快照'
    Record-Case 'parameter_errors_exit_2_without_session' @{ count = $invalidCommands.Count }

    $quality = Join-Path $runRoot 'QualitySettingsData.txt'
    Copy-Item -LiteralPath $QualitySource -Destination $quality
    $originalBytes = [IO.File]::ReadAllBytes($quality)
    $preview = Invoke-Cli 'profile-preview' @('profile','preview','--path',$quality,'--preset','competitive','--fps-cap','179')
    Require ($preview.data.original_hash -eq $sourceHash) '预览未对应实际配置副本指纹'
    Require (@($preview.data.changes).Count -gt 0) '配置副本没有候选差异，无法验证写入路径'
    Require ((Get-FileHash -LiteralPath $quality).Hash.ToLowerInvariant() -eq $sourceHash) '预览修改了文件'
    $null = Invoke-Cli 'profile-stale-hash' @('profile','apply','--path',$quality,'--preset','competitive','--fps-cap','179','--expected-hash',('0' * 64)) 1
    Require ((Get-FileHash -LiteralPath $quality).Hash.ToLowerInvariant() -eq $sourceHash) '错误 hash 请求修改了副本'
    $applied = Invoke-Cli 'profile-apply' @('profile','apply','--path',$quality,'--preset','competitive','--fps-cap','179','--expected-hash',$preview.data.original_hash)
    Require ((Get-FileHash -LiteralPath $quality).Hash.ToLowerInvariant() -eq $applied.data.applied_hash) 'apply 返回指纹不等于实际文件'
    $appliedBytes = [IO.File]::ReadAllBytes($quality)
    $backups = Invoke-Cli 'profile-backups' @('profile','backups')
    Require (@($backups.data | Where-Object { $_.backup_id -eq $applied.data.backup_id }).Count -eq 1) 'backups 未列出此次原件备份'
    [IO.File]::WriteAllBytes($quality, [byte[]]($appliedBytes + @(10,32)))
    $externalHash = (Get-FileHash -LiteralPath $quality).Hash
    $null = Invoke-Cli 'profile-restore-conflict' @('profile','restore','--id',$applied.data.backup_id) 1
    Require ((Get-FileHash -LiteralPath $quality).Hash -eq $externalHash) '恢复冲突覆盖了副本的外部修改'
    [IO.File]::WriteAllBytes($quality, $appliedBytes)
    $restored = Invoke-Cli 'profile-restore' @('profile','restore','--id',$applied.data.backup_id)
    Require ($restored.data.restored -eq $true) 'receipt 未标记 restored'
    Require ([Convert]::ToBase64String([IO.File]::ReadAllBytes($quality)) -eq [Convert]::ToBase64String($originalBytes)) '配置没有逐字节恢复原件'
    Record-Case 'profile_copy_transaction_and_conflicts' @{ backup_id = $applied.data.backup_id; original_hash = $sourceHash; applied_hash = $applied.data.applied_hash; source_untouched = $true }

    $fixtureExe = Join-Path $fixtureRoot 'Naraka.exe'
    Copy-Item -LiteralPath $FixturePath -Destination $fixtureExe
    Require ((Get-FileHash -LiteralPath $fixtureExe).Hash.ToLowerInvariant() -eq $fixtureHash) '复制的 fixture hash 不一致'
    $fixtureData = Join-Path $fixtureRoot 'NarakaBladepoint_Data'
    $null = New-Item -ItemType Directory -Path $fixtureData
    Copy-Item -LiteralPath $quality -Destination (Join-Path $fixtureData 'QualitySettingsData.txt')
    $fixtureLog = Join-Path $runRoot 'fixture-renderer.jsonl'
    $start = [Diagnostics.ProcessStartInfo]::new()
    $start.FileName = $fixtureExe; $start.UseShellExecute = $false; $start.CreateNoWindow = $true
    $start.WindowStyle = [Diagnostics.ProcessWindowStyle]::Hidden
    foreach ($argument in @($fixtureLog, '120', 'hidden')) { $start.ArgumentList.Add($argument) }
    $fixture = [Diagnostics.Process]::Start($start)
    $null = $fixture.Handle
    Start-Sleep -Milliseconds 750
    $baseline = Read-FixtureState
    Write-JsonFile (Join-Path $runRoot 'fixture-original-state.json') $baseline
    $rendererEvents = @(Get-Content -LiteralPath $fixtureLog | ForEach-Object { $_ | ConvertFrom-Json -AsHashtable })
    Require (@($rendererEvents | Where-Object { $_.event -eq 'device_created' -and $_.hresult -eq '0x00000000' }).Count -eq 1) 'D3D11 fixture 未创建硬件设备'
    Record-Case 'owned_d3d11_fixture_identity' @{ pid = $fixture.Id; actual_state = $baseline; fixture_hash = $fixtureHash; renderer = $rendererEvents }

    foreach ($preset in @('priority_above_normal','physical_cores','baseline')) {
        $run = Start-Cli "session-$preset" @('session','run','--pid',"$($fixture.Id)",'--preset',$preset,'--seconds','3')
        $control = Wait-RunReady $run
        if ($null -eq $control) {
            $failed = Complete-Cli $run
            if ($preset -eq 'physical_cores' -and $failed.ExitCode -eq 1 -and $failed.Json.error -match 'SMT|处理器组|硬件拓扑') {
                $null = Read-FixtureState
                Require (-not (Test-Path -LiteralPath (Join-Path $dataRoot 'active-session.json'))) '不支持的拓扑留下活动日志'
                Record-Case 'session_physical_cores' @{ reason = $failed.Json.error } 'skipped_unsupported_hardware'
                continue
            }
            throw "会话未建立：$preset；$($failed.Stdout)"
        }
        $activeState = Read-FixtureState
        if ($preset -eq 'priority_above_normal') { Require ($activeState.Priority -eq 0x8000) 'AboveNormal 候选没有实际生效' }
        if ($preset -eq 'physical_cores') { Require ($activeState.CpuSets.Count -gt 0) 'physical_cores 没有实际默认 CPU Sets' }
        if ($preset -eq 'baseline') {
            Require ($activeState.Priority -eq $baseline.Priority -and ($activeState.CpuSets -join ',') -eq ($baseline.CpuSets -join ',')) 'baseline 修改了进程设置'
        }
        Require ($activeState.Affinity -eq $baseline.Affinity) '候选不应修改硬亲和性'
        $completed = Complete-Cli $run 15
        Require ($completed.ExitCode -eq 0 -and $completed.Json.data.restored -eq $true) "timed 会话未成功完成：$($completed.Stdout)"
        $actual = Assert-Restored $control.session.id
        Record-Case "session_$preset" @{ active = $activeState; restored = $actual; session_id = $control.session.id }
    }

    $run = Start-Cli 'session-cancel' @('session','run','--pid',"$($fixture.Id)",'--preset','priority_above_normal','--seconds','60')
    $control = Wait-RunReady $run
    Require ($null -ne $control) '取消验收的会话未建立'
    $lockDenied = Invoke-Cli 'concurrent-controller-refused' @('status') 1
    Require ($lockDenied.error -match '控制器|正在使用') '并发命令没有因控制器占用而拒绝'
    $status = Invoke-Cli 'running-control-status' @('capture','status')
    Require ($status.data.owner_alive -eq $true -and $status.data.run_id -eq $control.run_id) 'status 不是当前存活控制器'
    $null = Invoke-Cli 'cancel-wrong-id' @('capture','cancel','--id','999-1') 1
    Require (-not $run.Process.HasExited) '错误 ID 取消了当前运行'
    Require ((Read-FixtureState).Priority -eq 0x8000) '错误 ID 导致候选提前恢复'
    $cancelled = Invoke-Cli 'cancel-correct-id' @('capture','cancel','--id',$control.run_id)
    Require ($cancelled.data.cancel_requested -eq $true) '未递交正确取消请求'
    $completed = Complete-Cli $run 15
    Require ($completed.ExitCode -eq 130 -and $completed.Json.data.restored -eq $true) '取消没有以 130 返回并恢复'
    $actual = Assert-Restored $control.session.id
    Record-Case 'concurrent_lock_wrong_and_correct_cancel' @{ run_id = $control.run_id; exit_code = $completed.ExitCode; restored = $actual }

    # 只强制终止自有 CLI 子进程，保留其进程句柄；验证死控制器与遗留 journal。
    $run = Start-Cli 'session-crash' @('session','run','--pid',"$($fixture.Id)",'--preset','priority_above_normal','--seconds','60')
    $control = Wait-RunReady $run
    Require ($null -ne $control) '持久恢复验收的会话未建立'
    $run.Process.Kill()
    $null = Complete-Cli $run 10 -AllowNonJson
    $journal = Join-Path $dataRoot 'active-session.json'
    Require (Test-Path -LiteralPath $journal) '强制退出后恢复记录丢失'
    $journalHash = (Get-FileHash -LiteralPath $journal).Hash
    $deadStatus = Invoke-Cli 'dead-controller-status' @('capture','status')
    Require ($deadStatus.data.owner_alive -eq $false) '已退出控制器被创建时间误判为存活'
    $null = Invoke-Cli 'cancel-dead-owner' @('capture','cancel','--id',$control.run_id) 1
    $null = Invoke-Cli 'refuse-unrecovered-session' @('session','run','--pid',"$($fixture.Id)",'--preset','baseline','--seconds','1') 1
    Require ((Get-FileHash -LiteralPath $journal).Hash -eq $journalHash) '被拒绝的新 run 改写或清除了旧 journal'
    Require ((Read-FixtureState).Priority -eq 0x8000) '被拒绝的新 run 擅自恢复了上一个会话'
    $recovery = Invoke-Cli 'session-recover' @('session','recover')
    Require ($recovery.data.state -eq 'idle') '显式 recover 未回到 idle'
    $actual = Assert-Restored $control.session.id
    Record-Case 'dead_owner_pending_journal_and_explicit_recovery' @{ old_run_id = $control.run_id; unchanged_pending_hash = $journalHash; restored = $actual }

    $baselineIds = [Collections.Generic.List[string]]::new()
    $candidateIds = [Collections.Generic.List[string]]::new()
    for ($pair = 0; $pair -lt 3; $pair++) {
        foreach ($kind in @('baseline','candidate')) {
            $count = if ($kind -eq 'baseline') { 1200 } else { 2400 }
            $frameMs = if ($kind -eq 'baseline') { 20 } else { 10 }
            $csvPath = Join-Path $runRoot "SYNTHETIC-$kind-$pair.csv"
            $builder = [Text.StringBuilder]::new('Application,ProcessID,SwapChainAddress,FrameType,CPUStartTime,FrameTime,DisplayedTime' + "`n")
            for ($i = 0; $i -lt $count; $i++) {
                $null = $builder.AppendLine(('Naraka.exe,{0},0x1,Application,{1},{2},NA' -f (4200 + $pair), ($pair * 100000 + $i * $frameMs), $frameMs))
            }
            [IO.File]::WriteAllText($csvPath, $builder.ToString(), $utf8)
            $imported = Invoke-Cli "import-$kind-$pair" @('benchmark','import','--path',$csvPath,'--label',"SYNTHETIC-$kind-$pair",'--scenario','SYNTHETIC fixture parser only; not game measurement')
            Require ($imported.data.source -eq 'import' -and $imported.data.status -eq 'completed') '合成 CSV 未明确标为 import'
            Require ($imported.data.analysis.valid_frames -eq $count) '合成 CSV 解析帧数不符'
            if ($kind -eq 'baseline') { $baselineIds.Add($imported.data.id) } else { $candidateIds.Add($imported.data.id) }
        }
    }
    $listed = Invoke-Cli 'benchmark-list' @('benchmark','list')
    Require (@($listed.data).Count -eq 6) '隔离目录应仅列出 6 份合成导入记录'
    $comparison = Invoke-Cli 'benchmark-compare-synthetic' @('benchmark','compare','--baseline',($baselineIds -join ','),'--candidate',($candidateIds -join ','))
    Require ($comparison.data.pair_count -eq 3) '未生成三对合成统计比较'
    Require ($comparison.data.conclusion_allowed -eq $false -and $comparison.data.strictly_comparable -eq $false) '合成导入被误报为可确认性能提升'
    Require (($comparison.data.reasons -join ' ') -match '导入 CSV') '比较没有明确导入环境未核验'
    $null = Invoke-Cli 'benchmark-duplicate-rejected' @('benchmark','compare','--baseline',$baselineIds[0],'--candidate',$baselineIds[0]) 1
    Record-Case 'synthetic_import_list_compare_no_performance_claim' @{ baseline_ids = $baselineIds.ToArray(); candidate_ids = $candidateIds.ToArray(); comparison = $comparison.data }

    Require ((Get-FileHash -LiteralPath $QualitySource).Hash.ToLowerInvariant() -eq $sourceHash) '真实配置源文件指纹变化；脚本从未写入该路径'
    Record-Case 'installed_quality_source_unchanged' @{ sha256 = $sourceHash }
    $script:report.status = if (@($script:cases | Where-Object { $_.status -like 'skipped*' }).Count) { 'passed_with_hardware_skip' } else { 'passed' }
} catch {
    $script:failure = $_
    $script:report.status = 'failed'
    $script:report.error = $_.Exception.Message
} finally {
    # 不按进程名清理，只处理本脚本拥有的 CLI/fixture 句柄，失败证据目录永久保留。
    foreach ($item in $script:children.ToArray()) {
        if (-not $item.Process.HasExited) {
            try {
                $control = Read-Control
                if ($control -and $control.owner_pid -eq $item.Process.Id) {
                    $null = Invoke-Cli 'cleanup-cancel' @('capture','cancel','--id',$control.run_id)
                    $null = $item.Process.WaitForExit(10000)
                }
            } catch { $script:report.cleanup += $_.Exception.Message }
            if (-not $item.Process.HasExited) { $item.Process.Kill(); $item.Process.WaitForExit() }
        }
    }
    if ($fixture -and -not $fixture.HasExited -and (Test-Path -LiteralPath (Join-Path $dataRoot 'active-session.json'))) {
        try {
            $recovered = Invoke-Cli 'cleanup-recover' @('session','recover')
            $script:report.cleanup += @{ recovery = $recovered }
        } catch { $script:report.cleanup += $_.Exception.Message }
    }
    if ($fixture -and -not $fixture.HasExited) { $fixture.Kill(); $fixture.WaitForExit() }
    foreach ($item in $script:children.ToArray()) { $item.Process.Dispose() }
    if ($fixture) { $fixture.Dispose() }
    $script:report.finished_at = [DateTime]::UtcNow.ToString('o')
    $script:report.quality_source_unchanged_at_end = (Get-FileHash -LiteralPath $QualitySource).Hash.ToLowerInvariant() -eq $sourceHash
    Save-Report
}
[pscustomobject]@{ status = $script:report.status; report = (Join-Path $runRoot 'report.json'); run_directory = $runRoot; game_acceptance = 'not_run'; etw_capture = 'not_run_separate_acceptance' } | ConvertTo-Json
if ($script:failure) { throw $script:failure }
