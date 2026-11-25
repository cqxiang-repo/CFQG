param([switch]$DryRun, [switch]$Resume)
$ErrorActionPreference = 'Stop'
$runner = Join-Path $PSScriptRoot 'run_claims.py'
$runArgs = @($runner)
if ($DryRun) { $runArgs += '--dry-run' }
if ($Resume) { $runArgs += '--resume' }
& python @runArgs
exit $LASTEXITCODE
