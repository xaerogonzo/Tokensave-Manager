# Runs inside the sandbox: takes numbered, checked scripts from C:\share\cmd, answers each in C:\out.
# It executes a request and reports what happened; it decides nothing about the application.
# Order of files written per step: N.start, then N.json (atomically), then N.done LAST.
$slug = (Get-Content C:\share\project.json -Raw | ConvertFrom-Json).slug
$once = New-Object System.Threading.Mutex($false, "$slug-sandbox-agent")
if (-not $once.WaitOne(0)) { return }
. ([scriptblock]::Create((Get-Content C:\share\input.ps1 -Raw)))
$run = (Get-Content C:\share\run.txt -Raw).Trim()

function Get-BodyHash([string]$body) {
	$norm = $body -replace "`r`n", "`n"
	[BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash([Text.Encoding]::UTF8.GetBytes($norm))).Replace('-', '').ToLower()
}

function Write-Result([int]$n, $result) {
	$json = $result | ConvertTo-Json -Depth 5
	[IO.File]::WriteAllText("C:\out\$n.json.tmp", $json, (New-Object Text.UTF8Encoding($false)))
	Move-Item "C:\out\$n.json.tmp" "C:\out\$n.json" -Force
	Set-Content "C:\out\$n.done" ''
}

$screen = Get-ScreenSize
Set-Content C:\out\ready "screen $screen dpi $(Get-Dpi) run $run"
$n = 1
while ($true) {
	$next = "C:\share\cmd\$n.ps1"
	if (-not (Test-Path $next)) { Set-Content C:\out\heartbeat (Get-Date -Format o); Start-Sleep -Milliseconds 150; continue }
	Set-Content "C:\out\$n.start" ''
	$text = (Get-Content $next -Raw).TrimStart([char]0xFEFF)
	$first, $body = $text -split "`n", 2
	$result = [ordered]@{ run = $run; seq = $n; sha256 = ''; status = 'error'; output = ''; error = '' }
	try {
		if (-not $first.StartsWith('# SBX ')) { throw 'script has no SBX header' }
		$h = $first.Substring(6) | ConvertFrom-Json
		$result.sha256 = $h.sha256
		if ($h.run -ne $run -or $h.seq -ne $n) { throw "script is for run $($h.run) step $($h.seq), not run $run step $n" }
		if ((Get-BodyHash $body) -ne $h.sha256) { throw 'script body does not match its hash' }
		# a timeout is enforced in a job so one stuck step cannot stop the agent answering
		# The init script is a FILE reference: pasting input.ps1's text into it grew the job's command line past the 32,768-character limit ("filename or extension is too long").
		$job = Start-Job -InitializationScript { . C:\share\input.ps1 } -ScriptBlock { param($b) . ([scriptblock]::Create($b)) *>&1 | Out-String -Width 300 } -ArgumentList $body
		if (Wait-Job $job -Timeout ([int]$h.timeout)) {
			$result.output = (Receive-Job $job) -join "`n"
			$result.status = 'ok'
			if ($job.State -eq 'Failed') { $result.status = 'error'; $result.error = $job.ChildJobs[0].JobStateInfo.Reason.Message }
		} else { $result.status = 'timeout'; $result.error = "no end after $($h.timeout) s" }
		Remove-Job $job -Force
	}
	catch { $result.error = "$($_.Exception.Message)" }
	Write-Result $n $result
	$n++
}
