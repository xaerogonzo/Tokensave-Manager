#requires -Version 5.1
<#
Runs a project's FROZEN build (named in sandbox-project.json) inside Windows Sandbox, a second Windows with its own mouse and
keyboard, and sends it PowerShell one numbered, checked script at a time. See docs/SANDBOX_GUI_TESTING.md.

  sandbox.ps1 preflight                           is the sandbox usable at all? (BLOCKED, not an app failure)
  sandbox.ps1 start [-App <folder with the built app>]   (default: "app" in sandbox-project.json)
  sandbox.ps1 run 'Shot first'                    run code in the guest; input.ps1 lists what exists
  sandbox.ps1 run -File guest\Probe-Ui.ps1
  sandbox.ps1 stop

Host layout (one folder per run, so no stale answer can be mistaken for a new one):
  <Work>\runs\<run-id>\share   read-only in the guest at C:\share  (scripts, agent, inventory)
  <Work>\runs\<run-id>\out     writable in the guest at C:\out     (results, screenshots, app data + log)
The build is mapped read-only at C:\app. No ORCA, Vina or xtb is mapped. The sandbox has no network,
and no clipboard, audio, video or printer sharing with this machine.
#>
param(
	[Parameter(Mandatory, Position = 0)][ValidateSet('preflight', 'start', 'run', 'stop')][string]$Command,
	[Parameter(Position = 1)][string]$Code,
	[string]$File,
	[string]$Work = '',
	[string]$App = '',
	[string[]]$Map = @(),
	[int]$Seconds = 120,
	[string]$Desc = ''
)
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
# The ONE project-specific file. Everything else in this folder is the reusable kit (see README.md).
$projectFile = Join-Path $here 'sandbox-project.json'
if (-not (Test-Path $projectFile)) { throw "BLOCKED: no sandbox-project.json next to sandbox.ps1" }
$project = Get-Content $projectFile -Raw | ConvertFrom-Json
if (-not $Work) { $Work = $project.work }
if (-not $App) { $App = $project.app }
$py = Join-Path $here 'host\sbx_protocol.py'
$stateFile = Join-Path $Work 'current.json'   # { id: sandbox id, run: run id, share, out }

function Get-State { if (Test-Path $stateFile) { Get-Content $stateFile -Raw | ConvertFrom-Json } }

function Invoke-InSandbox([string]$body, [int]$timeout, [string]$desc) {
	$state = Get-State
	if (-not $state) { throw 'No sandbox of ours is running. Use: sandbox.ps1 start' }
	$cmds = Join-Path $state.share 'cmd'
	$seq = 1
	while (Test-Path (Join-Path $cmds "$seq.ps1")) { $seq++ }
	# body hash exactly as the guest recomputes it (LF line ends, UTF-8)
	$norm = $body -replace "`r`n", "`n"
	$sha = [BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash([Text.Encoding]::UTF8.GetBytes($norm))).Replace('-', '').ToLower()
	$header = [ordered]@{ desc = $desc; run = $state.run; seq = $seq; sha256 = $sha; timeout = $timeout } | ConvertTo-Json -Compress
	$tmp = Join-Path $cmds "$seq.part"
	[IO.File]::WriteAllText($tmp, "# SBX $header`n$norm", (New-Object Text.UTF8Encoding($false)))
	Rename-Item $tmp "$seq.ps1"     # the guest only reads a finished name
	$done = Join-Path $state.out "$seq.done"
	$until = (Get-Date).AddSeconds($timeout + 10)
	while (-not (Test-Path $done)) {
		if ((Get-Date) -gt $until) {
			$where = if (Test-Path (Join-Path $state.out "$seq.start")) { 'started and then hung' } else { 'was never picked up (agent dead?)' }
			throw "No answer to step $seq after $timeout s: it $where."
		}
		Start-Sleep -Milliseconds 200
	}
	$raw = Get-Content (Join-Path $state.out "$seq.json") -Raw | ConvertFrom-Json
	if ($raw.run -ne $state.run -or $raw.seq -ne $seq -or $raw.sha256 -ne $sha) { throw "Result for step $seq is not the answer to what was sent (run/seq/hash differ)." }
	if ($raw.status -ne 'ok') { Write-Warning "step $seq $($raw.status): $($raw.error)" }
	$raw.output
}

switch ($Command) {
	'preflight' {
		$wsb = Get-Command wsb -ErrorAction SilentlyContinue
		if (-not $wsb) { 'BLOCKED: wsb.exe not found (needs Windows 11 24H2 with Windows Sandbox turned on)'; return }
		$help = (wsb --help 2>&1 | Out-String)
		foreach ($word in 'start', 'exec', 'connect', 'stop') { if ($help -notmatch $word) { "BLOCKED: wsb has no '$word' command"; return } }
		"wsb found at $($wsb.Source); commands present. Whether the Windows feature is enabled shows on the first start."
		return
	}
	'stop' {
		$state = Get-State
		if (-not $state) { 'no sandbox of ours is running'; return }
		wsb stop --id $state.id
		Remove-Item $stateFile
		'stopped'
		return
	}
	'run' {
		if ($File) { $Code = Get-Content $File -Raw }
		Invoke-InSandbox $Code $Seconds $Desc
		return
	}
}

# ---- start ----
if (Get-State) { throw 'A sandbox is already running. Use: sandbox.ps1 stop' }
if (-not (Test-Path (Join-Path $App $project.exe))) { throw "BLOCKED: no frozen build ($($project.exe)) at $App" }
$run = (Get-Date -Format 'yyyyMMdd-HHmmss')
$runDir = Join-Path $Work "runs\$run"
$share = Join-Path $runDir 'share'; $out = Join-Path $runDir 'out'; $cmds = Join-Path $share 'cmd'
New-Item -ItemType Directory -Force $cmds, $out | Out-Null
Copy-Item (Join-Path $here 'agent.ps1'), (Join-Path $here 'input.ps1'), $projectFile $share -Force
Rename-Item (Join-Path $share 'sandbox-project.json') 'project.json'
Copy-Item (Join-Path $here 'guest') $share -Recurse -Force
Set-Content (Join-Path $share 'run.txt') $run

$folders = @("$App=C:\app=true", "$share=C:\share=true", "$out=C:\out=false") + ($Map | ForEach-Object { "$_=true" })
$xml = foreach ($f in $folders) {
	$hostDir, $guestDir, $ro = $f -split '=', 3
	"<MappedFolder><HostFolder>$([Security.SecurityElement]::Escape($hostDir))</HostFolder><SandboxFolder>$guestDir</SandboxFolder><ReadOnly>$ro</ReadOnly></MappedFolder>"
}
$config = "<Configuration><VGpu>Enable</VGpu><Networking>Disable</Networking><ClipboardRedirection>Disable</ClipboardRedirection><AudioInput>Disable</AudioInput><VideoInput>Disable</VideoInput><PrinterRedirection>Disable</PrinterRedirection><ProtectedClient>Disable</ProtectedClient><MemoryInMB>8192</MemoryInMB><MappedFolders>$($xml -join '')</MappedFolders></Configuration>"
Set-Content (Join-Path $runDir 'sandbox.wsb.xml') $config

$t0 = Get-Date
$started = wsb start --raw --config $config | Out-String
if ($LASTEXITCODE) { throw "BLOCKED: the sandbox did not start: $started" }
$id = ($started | ConvertFrom-Json).Id
[ordered]@{ id = $id; run = $run; share = $share; out = $out } | ConvertTo-Json | Set-Content $stateFile

Start-Process wsb -ArgumentList 'connect', '--id', $id -WindowStyle Hidden

$agent = 'powershell -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File C:\share\agent.ps1'
$ready = Join-Path $out 'ready'
$until = (Get-Date).AddSeconds($Seconds)
$next = Get-Date
while (-not (Test-Path $ready)) {
	if ((Get-Date) -gt $until) { throw 'The sandbox opened but the agent did not start. sandbox.ps1 stop closes it.' }
	if ((Get-Date) -gt $next) {
		Start-Process wsb -ArgumentList 'exec', '--id', $id, '--run-as', 'ExistingLogin', '--command', "`"$agent`"" -WindowStyle Hidden
		$next = (Get-Date).AddSeconds(15)
	}
	Start-Sleep -Milliseconds 500
}
"ready after $([int]((Get-Date) - $t0).TotalSeconds) s, run ${run}: $(Get-Content $ready -Raw)"
