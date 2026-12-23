<#
.SYNOPSIS
Request a graceful checkpointed stop of the local Spedicus trainer.
.EXAMPLE
.\STOP-TRAINING.ps1
.EXAMPLE
.\STOP-TRAINING.ps1 -CpuSmoke
#>
[CmdletBinding()]
param([switch] $CpuSmoke)
$ErrorActionPreference = 'Stop'
$Profile = if ($CpuSmoke) { 'cpu-smoke' } else { 'gpu8' }
$RunDir = Join-Path $PSScriptRoot "runs\$Profile"
if (-not (Test-Path -LiteralPath $RunDir -PathType Container)) {
    throw "No matching run directory exists: $RunDir"
}
[IO.File]::WriteAllText((Join-Path $RunDir 'STOP'), "Operator requested stop." + [Environment]::NewLine)
Write-Host 'Stop requested. Wait for the trainer to acknowledge the STOP file and finish its checkpoint.'
Write-Host 'The STOP file remains until deliberately cleared with Start-Training.ps1 -ResumeAfterStop.'
