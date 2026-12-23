<#
.SYNOPSIS
Start a bounded, local-only Spedicus training session and automatically resume if possible.
.DESCRIPTION
Requires an existing .venv with PyTorch installed. No software installation,
driver changes, administrator rights, scheduled tasks, or network calls.
.EXAMPLE
.\Start-Training.ps1
.EXAMPLE
.\Start-Training.ps1 -MaxHours 8 -MaxSteps 6000
.EXAMPLE
.\Start-Training.ps1 -CpuSmoke
#>
[CmdletBinding()]
param(
    [switch] $CpuSmoke,
    [ValidateRange(0.01, 12.0)][double] $MaxHours = 4.0,
    [ValidateRange(1, 2000000)][int] $MaxSteps = 3000,
    [switch] $ResumeAfterStop,
    [string] $TrainFile,
    [string] $ValidationFile
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
$Python = Join-Path $Root '.venv\Scripts\python.exe'
$Profile = if ($CpuSmoke) { 'cpu-smoke' } else { 'gpu8' }
$RunDir = Join-Path $Root "runs\$Profile"
$Lock = $null

if ($CpuSmoke) {
    if (-not $PSBoundParameters.ContainsKey('MaxSteps')) { $MaxSteps = 25 }
    if (-not $PSBoundParameters.ContainsKey('MaxHours')) { $MaxHours = 0.10 }
}

Push-Location -LiteralPath $Root
try {
    if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
        throw 'Missing .venv\Scripts\python.exe. Complete the setup in docs\UNATTENDED.md first.'
    }
    if ([bool] $TrainFile -ne [bool] $ValidationFile) {
        throw 'Supply both -TrainFile and -ValidationFile, or neither to use the included curriculum.'
    }
    if ($TrainFile) {
        $TrainFile = (Resolve-Path -LiteralPath $TrainFile).ProviderPath
        $ValidationFile = (Resolve-Path -LiteralPath $ValidationFile).ProviderPath
    } else {
        $DataDir = Join-Path $Root 'data\curriculum'
        $TrainFile = Join-Path $DataDir 'train.txt'
        $ValidationFile = Join-Path $DataDir 'validation.txt'
        $Manifest = Join-Path $DataDir 'manifest.json'
        $DatasetPaths = @($TrainFile, $ValidationFile, $Manifest)
        $Existing = @($DatasetPaths | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf }).Count
        if ($Existing -eq 0) {
            Write-Host 'Creating the deterministic offline starter curriculum.'
            & $Python (Join-Path $Root 'scripts\build_curriculum.py') --output-dir $DataDir
            if ($LASTEXITCODE -ne 0) { throw "Curriculum generation failed ($LASTEXITCODE)." }
        } elseif ($Existing -ne $DatasetPaths.Count) {
            throw "Incomplete curriculum at $DataDir. Review those files; the launcher will not overwrite them."
        }
        foreach ($DataPath in $DatasetPaths) {
            if (-not (Test-Path -LiteralPath $DataPath -PathType Leaf)) {
                throw "Expected curriculum file is missing: $DataPath"
            }
        }
    }
    if (-not (Test-Path -LiteralPath $TrainFile -PathType Leaf)) { throw 'Training file must be a regular file.' }
    if (-not (Test-Path -LiteralPath $ValidationFile -PathType Leaf)) { throw 'Validation file must be a regular file.' }
    if ($TrainFile -eq $ValidationFile) { throw 'Train and validation must be different files.' }

    # Enforce same-session exclusion in Windows including other invocations of this launcher.
    [void] [IO.Directory]::CreateDirectory($RunDir)
    $LockFile = Join-Path $RunDir '.launcher.lock'
    try {
        $Lock = [IO.File]::Open($LockFile, 'OpenOrCreate', 'ReadWrite', 'None')
    } catch {
        throw "Unable to acquire run lock for $RunDir. Check whether another launcher is running."
    }

    $StopFile = Join-Path $RunDir 'STOP'
    if (Test-Path -LiteralPath $StopFile) {
        if (-not $ResumeAfterStop) {
            throw 'A STOP request is present. Use -ResumeAfterStop only when you intend to restart.'
        }
        Remove-Item -LiteralPath $StopFile
    }

    Write-Host 'Checking local Python/PyTorch installation and detected hardware.'
    & $Python (Join-Path $Root 'scripts\hardware_check.py')
    if ($LASTEXITCODE -ne 0) { throw 'Hardware check failed. Verify your local PyTorch installation.' }
    if (-not $CpuSmoke) {
        & $Python -c "import torch; raise SystemExit(0 if torch.cuda.is_available() else 1)"
        if ($LASTEXITCODE -ne 0) {
            throw 'CUDA unavailable; install a compatible CUDA-enabled PyTorch build, or use -CpuSmoke for a tiny CPU-only check.'
        }
        # The Python trainer checks telemetry before training, including
        # standard nvidia-smi.exe installation paths outside PATH.
    }

    $Arguments = @(
        (Join-Path $Root 'scripts\autotrain.py'),
        '--profile', $Profile,
        '--data', $TrainFile,
        '--validation', $ValidationFile,
        '--run-dir', $RunDir,
        '--max-hours', $MaxHours.ToString([Globalization.CultureInfo]::InvariantCulture),
        '--max-steps', $MaxSteps.ToString([Globalization.CultureInfo]::InvariantCulture)
    )
    if (-not $CpuSmoke) {
        $Arguments += @('--vram-gib', '4', '--max-temp', '75')
    }
    if (Test-Path -LiteralPath (Join-Path $RunDir 'latest.pt') -PathType Leaf) {
        $Arguments += '--resume'
        Write-Host 'Resuming from the latest checkpoint. MaxSteps remains the cumulative target.'
    } else {
        Write-Host 'Starting a new independent training run.'
    }
    Write-Host "Profile: $Profile   Cumulative step limit: $MaxSteps   Session hour limit: $MaxHours"
    Write-Host "To request a checkpointed stop, run .\STOP-TRAINING.ps1$(if ($CpuSmoke) { ' -CpuSmoke' }) in another PowerShell window."
    if (-not $CpuSmoke) {
        Write-Host 'GPU temperature stop: 75 C; PyTorch allocator target: 4 GiB (not a total-system VRAM, power, or cooling guarantee).'
    }
    & $Python @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Trainer exited with code $LASTEXITCODE; review the output before restarting." }
    Write-Host "Training session ended. Review $RunDir for available checkpoints and metrics."
} finally {
    if ($null -ne $Lock) { $Lock.Dispose() }
    Pop-Location
}
