# The menu crawl: every command in the inventory, reached through REAL clicks on the menu bar.
# The guest reports facts only (events.jsonl); the host judges them (host/sbx_judge.py).
# Usage (sourced after input.ps1, Start-App.ps1, Check-App.ps1):
#   Invoke-MenuCrawl -Inventory C:\share\menu_inventory.json [-Only 'File'] [-Limit 0]
# Exit commands run last. An entry is activated only through its menu: never through a shortcut or UIA Invoke.

# Owned windows (dialogs) are DESCENDANTS of the main window in UIA, not children of the desktop: measured
# with the Open Project file dialog, which a desktop-level search did not list.
function Get-AppWindows {
	if (-not (Get-AppProcess)) { return @() }
	@(Find-Ui -Type Window | ForEach-Object { $_.Name })
}

function Close-Menus { if (-not (Get-AppProcess)) { return }; 1..3 | ForEach-Object { if (@(Find-Ui -Type MenuItem | Where-Object { $_.Y -gt 62 }).Count -gt 0) { Press Escape } } }

# Walk 'Tools > Reference' to the leaf. Returns result + the leaf hit when it got there.
function Open-MenuPath([string]$path, [string]$label) {
	$parts = @($path -split ' > ')
	Close-Menus
	$top = Click-Ui ($parts[0] -replace '&', '') 'MenuItem'
	if ($top.result -ne 'clicked') { return @{ nav = 'nav_failed'; detail = "top menu '$($parts[0])': $($top.result)" } }
	Start-Sleep -Milliseconds 400
	foreach ($seg in @($parts | Select-Object -Skip 1)) {
		if (-not $seg) { continue }
		$hit = @(Find-Ui -Name $seg -Type MenuItem -Exact | Where-Object { $_.Y -gt 62 })
		if ($hit.Count -ne 1) { return @{ nav = $(if ($hit.Count -eq 0) { 'not_found' } else { 'ambiguous' }); detail = "submenu '$seg'" } }
		$pt = Get-ClickPoint $hit[0]; Click $pt[0] $pt[1]; Rest-Pointer $pt[0] $pt[1] 400
	}
	$leaf = @(Find-Ui -Name ($label -replace '&', '') -Type MenuItem -Exact | Where-Object { $_.Y -gt 62 })
	# Edit > Undo/Redo carry the last action in their text at run time; match on the verb
	if ($leaf.Count -eq 0 -and $label -match '^(Undo|Redo)\b') { $leaf = @(Find-Ui -Name $Matches[1] -Type MenuItem | Where-Object { $_.Y -gt 62 -and $_.Name -like "$($Matches[1])*" }) }
	if ($leaf.Count -eq 0) { return @{ nav = 'not_found'; detail = "entry '$label'" } }
	if ($leaf.Count -gt 1) { return @{ nav = 'ambiguous'; detail = "$($leaf.Count) entries named '$label'" } }
	if (-not $leaf[0].Enabled) { return @{ nav = 'disabled'; hit = $leaf[0] } }
	@{ nav = 'ready'; hit = $leaf[0] }
}

function Add-Event($e) { ($e | ConvertTo-Json -Compress -Depth 5) | Add-Content -Path C:\out\events.jsonl -Encoding UTF8 }

function Invoke-MenuCrawl([string]$Inventory, [string]$Only = '', [int]$Limit = 0, [string[]]$Ids = @()) {
	. C:\share\guest\Check-App.ps1
	$rows = @(Get-Content $Inventory -Raw -Encoding UTF8 | ConvertFrom-Json | ForEach-Object { $_ })
	if ($Only) { $rows = @($rows | Where-Object { $_.path -eq $Only -or $_.path -like "$Only > *" }) }
	$isExit = { param($r) $r.id -in 'exit', 'quit' }
	$rows = @($rows | Where-Object { -not (& $isExit $_) }) + @($rows | Where-Object { & $isExit $_ })
	if ($Ids.Count) { $rows = @($rows | Where-Object { $_.id -in $Ids }) }
	if ($Limit) { $rows = $rows | Select-Object -First $Limit }
	$mainTitle = (Get-AppProcess).MainWindowTitle
	$n = 0
	foreach ($row in $rows) {
		$n++
		$ev = [ordered]@{ step = "menu-$n"; command_id = $row.id; title = "$($row.path) > $($row.label)"; action = 'open through the menu bar, click it'; time = (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') }
		$policy = if ($row.id -in 'exit', 'quit') { 'exit' } elseif ($row.checkable) { 'toggle' } else { 'activate' }
		$ev.policy = $policy; $ev.enabled = $row.enabled; $ev.has_reason = [bool]($row.tooltip -or $row.status_tip)
		try {
			if (-not (Focus-App)) { $ev.focus = 'could not bring the application to the front' }
			$nav = Open-MenuPath $row.path $row.label
			$ev.nav = $nav.nav; if ($nav.detail) { $ev.nav_detail = $nav.detail }
			$shotName = ('menu-{0:D3}' -f $n)
			if ($nav.nav -eq 'ready') {
				$pt = Get-ClickPoint $nav.hit
				Shot "$shotName-menu" | Out-Null   # the menu as a person sees it, with the entry visible
				Click $pt[0] $pt[1]
				$ev.activated = $true
				Start-Sleep -Milliseconds 1200
				$wins = @(Get-AppWindows | Where-Object { $_ -and $_ -ne $mainTitle })
				$ev.new_windows = $wins
				$ev.screenshot = Shot $shotName
				if (-not (Test-Foreground)) { $ev.foreign_window = $true; Chord 'Menu', 'F4'; Start-Sleep -Milliseconds 600; Focus-App | Out-Null }   # an external program opened (a folder, a browser): it has focus, so Alt+F4 ends it
				if ($policy -eq 'toggle') { Open-MenuPath $row.path $row.label | Out-Null; $again = @(Find-Ui -Name ($row.label -replace '&', '') -Type MenuItem -Exact | Where-Object { $_.Y -gt 62 }); if ($again.Count -eq 1) { $p2 = Get-ClickPoint $again[0]; Click $p2[0] $p2[1] } }
				if ($wins.Count) {
					1..3 | ForEach-Object { if (@(Get-AppWindows | Where-Object { $_ -and $_ -ne $mainTitle }).Count) { Press Escape; Start-Sleep -Milliseconds 500 } }
					$left = @(Get-AppWindows | Where-Object { $_ -and $_ -ne $mainTitle })
					$ev.stuck_windows = $left
					if ($left.Count) { $ev.closed_by = 'Alt+F4'; Chord 'Menu', 'F4'; Start-Sleep -Milliseconds 600 }   # the dialog has focus: it is what Alt+F4 ends
				}
			} else {
				$ev.screenshot = Shot $shotName
			}
		} catch { $ev.nav = 'nav_failed'; $ev.nav_detail = "$($_.Exception.Message)" }
		Close-Menus
		$ev.health = (Check-App | ConvertFrom-Json)
		if (-not $ev.health.alive -and $policy -ne 'exit') {
			Add-Event $ev
			$r = Start-App
			Add-Event ([ordered]@{ step = "menu-$n-restart"; title = 'application restarted after the previous step'; status = 'UNJUDGED'; observed = ($r | ConvertTo-Json -Compress) })
			$mainTitle = (Get-AppProcess).MainWindowTitle
			continue
		}
		Add-Event $ev
		if ($policy -eq 'exit') { break }
	}
	"crawled $n entries"
}
