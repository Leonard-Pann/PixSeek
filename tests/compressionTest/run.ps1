# Convenience launcher: no pip installation is required.
param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Arguments)
$ErrorActionPreference = 'Stop'
$taskPython = $null
$taskPrefix = @()
foreach ($taskName in @('python', 'python3', 'py')) {
    $taskCommand = Get-Command $taskName -ErrorAction SilentlyContinue
    if ($taskCommand -and $taskCommand.Source -notlike '*WindowsApps\python*') {
        $taskPython = $taskCommand.Source
        if ($taskName -eq 'py') { $taskPrefix = @('-3') }
        break
    }
}
if (-not $taskPython) {
    $taskCandidates = @(
        (Join-Path $PSScriptRoot '..\..\.venv\Scripts\python.exe'),
        (Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe')
    )
    $taskPython = $taskCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
}
if (-not $taskPython) { throw 'Python 3.10+ introuvable. Installer Python ou lancer run_all.py avec son chemin absolu.' }
& $taskPython @taskPrefix -X utf8 (Join-Path $PSScriptRoot 'run_all.py') @Arguments
exit $LASTEXITCODE
