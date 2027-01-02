# One health observation of the application; the host turns it into a verdict (sbx_health.classify_process).
# Reports facts only: alive, answers-a-message, exit code, helper count, and crash artefacts newer than the app start.
function Check-App {
	$cfg = Get-Project
	$p = Get-AppProcess
	$alive = [bool]$p -and -not $p.HasExited
	$responsive = $null
	if ($alive) { $p.Refresh(); if ($p.MainWindowHandle -ne [IntPtr]::Zero) { $responsive = [RealInput]::Responds($p.MainWindowHandle, 3000) } }
	$exit = $null
	if (-not $alive -and $p) { $exit = $p.ExitCode }
	$pidFile = Get-Item 'C:\out\app.pid' -ErrorAction SilentlyContinue
	$since = if ($pidFile) { $pidFile.LastWriteTime } else { (Get-Date).AddHours(-1) }
	$crash = @()
	foreach ($dir in 'C:\Users\WDAGUtilityAccount\AppData\Local\CrashDumps', 'C:\ProgramData\Microsoft\Windows\WER\ReportArchive', 'C:\ProgramData\Microsoft\Windows\WER\ReportQueue') {
		if (Test-Path $dir) { $crash += Get-ChildItem $dir -Recurse -File -ErrorAction SilentlyContinue | Where-Object { $_.LastWriteTime -gt $since -and $_.Name -match $cfg.crash_pattern } | ForEach-Object { $_.FullName } }
	}
	$helpers = if ($cfg.helper_process) { @(Get-Process $cfg.helper_process -ErrorAction SilentlyContinue).Count } else { 0 }
	[pscustomobject]@{ alive = $alive; responsive = $responsive; exit_code = $exit; web_helpers = $helpers; crash_artifacts = $crash; foreground = (Test-Foreground); time = (Get-Date -Format o) } | ConvertTo-Json -Compress
}
