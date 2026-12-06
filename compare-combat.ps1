param(
    [ValidateSet('Combat', 'Attack', 'Strength', 'Defence', 'Ranged', 'Magic', 'Hitpoints', 'Prayer', 'Slayer')]
    [string]$Skill = 'Combat',
    [string]$Save,
    [string]$Exe,
    [string]$Loadout,
    [string]$Target,
    [string]$Output,
    [int]$Samples = 200,
    [int]$Top = 12,
    [double]$Hours = 1,
    [string]$Stance,
    [switch]$SavedStance,
    [switch]$NoPrayer,
    [switch]$Open,
    [ValidateRange(0, 65535)]
    [int]$Port = 0
)
$ErrorActionPreference = 'Stop'
$pythonPath = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) {
    throw 'Set up the environment: python -m venv .venv; .\.venv\Scripts\python.exe -m pip install -r tools\character_state\requirements.txt'
}
$entryPoint = if ($Open) { 'combat_web.py' } else { 'compare_combat.py' }
$scriptArgs = @('-X', 'utf8', '-I', (Join-Path $PSScriptRoot "tools\character_state\$entryPoint"),
    '--skill', $Skill, '--samples', $Samples, '--top', $Top, '--hours', $Hours.ToString([Globalization.CultureInfo]::InvariantCulture))
if ($Save) { $scriptArgs += @('--save', $Save) }
if ($Exe) { $scriptArgs += @('--exe', $Exe) }
if ($Loadout) { $scriptArgs += @('--loadout', $Loadout) }
if ($Target) { $scriptArgs += @('--target', $Target) }
if ($Stance) { $scriptArgs += @('--stance', $Stance) }
if ($Output) { $scriptArgs += @('--output', $Output) }
if ($SavedStance) { $scriptArgs += '--saved-stance' }
if ($NoPrayer) { $scriptArgs += '--no-prayer' }
if ($Open -and $PSBoundParameters.ContainsKey('Port')) { $scriptArgs += @('--port', $Port) }
& $pythonPath @scriptArgs
exit $LASTEXITCODE
