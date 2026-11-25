param(
    [switch]$DryRun,
    [switch]$Resume,
    [switch]$NoSemanticDedup,
    [int]$Target = 250,
    [string]$OutputDir = (Join-Path $PSScriptRoot 'outputs_v3'),
    [string[]]$Datasets = @('rocstories', 'share', 'msc', 'teleantifraud'),
    [int]$PilotSourceLimit = 0
)
$ErrorActionPreference = 'Stop'
$runner = Join-Path $PSScriptRoot 'run_claims.py'
$runArgs = @($runner, '--target', $Target, '--output-dir', $OutputDir, '--datasets') + $Datasets
if ($DryRun) { $runArgs += '--dry-run' }
if ($Resume) { $runArgs += '--resume' }
if ($NoSemanticDedup) { $runArgs += '--no-semantic-dedup' }
if ($PilotSourceLimit -gt 0) { $runArgs += @('--pilot-source-limit', $PilotSourceLimit) }
& python @runArgs
exit $LASTEXITCODE
