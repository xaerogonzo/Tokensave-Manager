# Keyboard phase: every default shortcut, and Tab order and focus return in the app's own dialogs.
# Facts go to C:\out\events.jsonl like the menu crawl; the host judges them. Needs Crawl-Menus.ps1 sourced first.

# Qt's portable text ("Ctrl+Shift+K") to .NET key names for Chord
function ConvertTo-KeyNames([string]$seq) {
	$names = @()
	foreach ($part in $seq -split '\+(?=.)') {
		$names += switch -Regex ($part) {
			'^Ctrl$' { 'ControlKey' } '^Shift$' { 'ShiftKey' } '^Alt$' { 'Menu' }
			'^,$' { 'Oemcomma' } '^\.$' { 'OemPeriod' }
			'^[0-9]$' { "D$part" }
			default { $part }
		}
	}
	$names
}

function Get-FocusInfo {
	try {
		$f = [Windows.Automation.AutomationElement]::FocusedElement
		$w = $f; $walker = [Windows.Automation.TreeWalker]::ControlViewWalker; $top = ''
		while ($w) { if ($w.Current.ControlType.ProgrammaticName -eq 'ControlType.Window') { $top = $w.Current.Name; break }; $w = $walker.GetParent($w) }
		[ordered]@{ name = $f.Current.Name; type = ($f.Current.ControlType.ProgrammaticName -replace 'ControlType\.', ''); id = $f.Current.AutomationId; cls = $f.Current.ClassName; window = $top; pid = $f.Current.ProcessId }
	} catch { [ordered]@{ name = ''; type = 'unknown'; window = ''; pid = 0 } }
}

function Close-AppDialogs([string]$mainTitle) {
	1..4 | ForEach-Object { if (@(Get-AppWindows | Where-Object { $_ -and $_ -ne $mainTitle }).Count) { Press Escape; Start-Sleep -Milliseconds 500 } }
	@(Get-AppWindows | Where-Object { $_ -and $_ -ne $mainTitle })
}

function Invoke-KeyCrawl([string[]]$Order) {
	. C:\share\guest\Check-App.ps1
	$mainTitle = (Get-AppProcess).MainWindowTitle
	$fix = Get-Content C:\share\menu_commands.json -Raw -Encoding UTF8 | ConvertFrom-Json | ForEach-Object { $_ }
	$n = 0
	foreach ($id in $Order) {
		$row = $fix | Where-Object { $_.id -eq $id }
		$n++
		$ev = [ordered]@{ step = "key-$n"; command_id = $id; title = "shortcut $($row.default) ($($row.label))"; action = "press $($row.default) with the main window focused"; time = (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'); policy = 'activate'; nav = 'ready'; enabled = $true; has_reason = $true }
		try {
			if (-not (Focus-App)) { $ev.nav = 'not_foreground' } else {
				$ev.focus_before = Get-FocusInfo
				Chord (ConvertTo-KeyNames $row.default)
				$ev.activated = $true
				Start-Sleep -Milliseconds 1300
				$ev.new_windows = @(Get-AppWindows | Where-Object { $_ -and $_ -ne $mainTitle })
				$ev.screenshot = Shot ('key-{0:D2}-{1}' -f $n, $id)
				$ev.stuck_windows = @(Close-AppDialogs $mainTitle)
				Press Escape   # a popup that is not a window (the palette) also closes on Escape
				Start-Sleep -Milliseconds 300
				$ev.focus_after = Get-FocusInfo
				if ($ev.stuck_windows.Count) { Chord 'Menu', 'F4'; Start-Sleep -Milliseconds 600 }
			}
		} catch { $ev.nav = 'nav_failed'; $ev.nav_detail = "$($_.Exception.Message)" }
		$ev.health = (Check-App | ConvertFrom-Json)
		Add-Event $ev
		if (-not $ev.health.alive) { $r = Start-App; Add-Event ([ordered]@{ step = "key-$n-restart"; title = 'restarted'; status = 'UNJUDGED'; observed = ($r | ConvertTo-Json -Compress) }); $mainTitle = (Get-AppProcess).MainWindowTitle }
	}
	"pressed $n shortcuts"
}

# Tab order and focus return in a dialog opened from the menu. One event per dialog.
function Invoke-FocusCrawl([object[]]$Dialogs) {
	. C:\share\guest\Check-App.ps1
	$mainTitle = (Get-AppProcess).MainWindowTitle
	$n = 0
	foreach ($d in $Dialogs) {
		$n++
		$ev = [ordered]@{ step = "focus-$n"; title = "Tab order and focus return: $($d.path) > $($d.label)"; action = 'open through the menu, press Tab 14 times, Shift+Tab 3 times, Escape'; time = (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') }
		try {
			Focus-App | Out-Null
			$before = Get-FocusInfo
			$nav = Open-MenuPath $d.path $d.label
			if ($nav.nav -ne 'ready') { $ev.status = 'DRIVER_ERROR'; $ev.observed = "could not reach the entry: $($nav.nav)"; Add-Event $ev; continue }
			$pt = Get-ClickPoint $nav.hit; Click $pt[0] $pt[1]; Start-Sleep -Milliseconds 1500
			$wins = @(Get-AppWindows | Where-Object { $_ -and $_ -ne $mainTitle })
			$ev.windows = $wins
			$ev.focus_on_open = Get-FocusInfo
			$seq = @()
			1..14 | ForEach-Object { Press Tab; Start-Sleep -Milliseconds 150; $f = Get-FocusInfo; $nm = if ($f.name) { $f.name } else { '(no name)' }; $seq += "$($f.type):$nm #$($f.id) <$($f.cls)>" }
			$back = @()
			1..3 | ForEach-Object { Chord 'ShiftKey', 'Tab'; Start-Sleep -Milliseconds 150; $f = Get-FocusInfo; $nm = if ($f.name) { $f.name } else { '(no name)' }; $back += "$($f.type):$nm #$($f.id) <$($f.cls)>" }
			$ev.tab_sequence = $seq; $ev.shift_tab = $back
			$ev.screenshot = Shot ('focus-{0:D2}' -f $n)
			$left = @(Close-AppDialogs $mainTitle)
			$ev.stuck_windows = $left
			Start-Sleep -Milliseconds 400
			$ev.focus_before = $before; $ev.focus_after = Get-FocusInfo
		} catch { $ev.status = 'DRIVER_ERROR'; $ev.observed = "$($_.Exception.Message)" }
		$ev.health = (Check-App | ConvertFrom-Json)
		Add-Event $ev
	}
	"focus-checked $n dialogs"
}
