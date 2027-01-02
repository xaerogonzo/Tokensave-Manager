# Starts the project's frozen app in the sandbox with a clean, known environment and records what it started.
# Usage (after input.ps1): Start-App [-Env @{ SOME_FLAG = 'x' }]
# What is project-specific comes from sandbox-project.json: the exe, the variable that moves the app's data and
# log folder onto C:\out\data (so the host can read the log live), and the variables cleared first so nothing leaks
# in from the host's own test runs. Settings kept in the registry are NOT redirected by that: the disposable
# guest isolates them.
function Start-App([hashtable]$Env = @{}, [int]$WaitSeconds = 0) {
	$cfg = Get-Project
	if (-not $WaitSeconds) { $WaitSeconds = if ($cfg.window_wait_seconds) { [int]$cfg.window_wait_seconds } else { 90 } }
	foreach ($v in $cfg.clear_env) { Remove-Item "Env:$v" -ErrorAction SilentlyContinue }
	foreach ($k in $Env.Keys) { Set-Item "Env:$k" $Env[$k] }
	if ($cfg.data_root_env) { Set-Item "Env:$($cfg.data_root_env)" 'C:\out\data' }
	$p = Start-Process "C:\app\$($cfg.exe)" -PassThru
	Set-Content C:\out\app.pid $p.Id
	$until = (Get-Date).AddSeconds($WaitSeconds)
	while ((Get-Date) -lt $until) {
		$p.Refresh()
		if ($p.HasExited) { return [pscustomobject]@{ started = $false; reason = "exited with code $($p.ExitCode) before a window appeared" } }
		if ($p.MainWindowHandle -ne [IntPtr]::Zero -and $p.MainWindowTitle) {
			Focus-App | Out-Null
			Start-Sleep 3  # let docks and web views settle; a photo taken earlier is of a half-built window
			return [pscustomobject]@{ started = $true; pid = $p.Id; title = $p.MainWindowTitle; screen = (Get-ScreenSize); dpi = (Get-Dpi); env = ($Env.Keys -join ',') }
		}
		Start-Sleep -Milliseconds 500
	}
	[pscustomobject]@{ started = $false; reason = "no main window after $WaitSeconds s" }
}
