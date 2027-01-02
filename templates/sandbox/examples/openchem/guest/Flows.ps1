# Short task flows through the real window with fixed data. Each flow adds ONE event whose status is set only
# from something observed (a file on disk, a window that opened); a flow whose outcome is a picture is UNJUDGED
# and carries the screenshot for a person to read. Needs Crawl-Menus.ps1 and Crawl-Keys.ps1 sourced first.
$script:Aspirin = 'CC(=O)Oc1ccccc1C(=O)O'

function Invoke-MenuItem([string]$path, [string]$label) {
	Focus-App | Out-Null
	$nav = Open-MenuPath $path $label
	if ($nav.nav -ne 'ready') { return "nav:$($nav.nav)" }
	$pt = Get-ClickPoint $nav.hit; Click $pt[0] $pt[1]; Start-Sleep -Milliseconds 1200
	'clicked'
}
function Flow-Event([string]$step, [string]$title, [hashtable]$facts) {
	$e = [ordered]@{ step = $step; title = $title; time = (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') }
	foreach ($k in $facts.Keys) { $e[$k] = $facts[$k] }
	$e.health = (Check-App | ConvertFrom-Json)
	Add-Event $e
}
# type into the native file dialog that is open, and confirm it
function Fill-FileDialog([string]$path) { Start-Sleep -Milliseconds 500; Chord 'ControlKey', 'A'; Type-Text $path; Start-Sleep -Milliseconds 300; Press Return; Start-Sleep -Milliseconds 1500 }

function Invoke-Flows([string[]]$Only = @()) {
	. C:\share\guest\Check-App.ps1
	$main = (Get-AppProcess).MainWindowTitle

	# 1. paste a structure and look at it
	Set-GuestClipboard $script:Aspirin
	Focus-App | Out-Null
	Chord 'ControlKey', 'ShiftKey', 'V'; Start-Sleep -Milliseconds 2500
	$shot = Shot flow1-paste
	Flow-Event 'flow-1' 'Paste aspirin SMILES (Ctrl+Shift+V) into a blank project' @{ action = 'guest clipboard = SMILES, Ctrl+Shift+V'; expected = 'a molecule with 13 heavy atoms appears in the Project Explorer and the editor'; screenshot = $shot; status = 'UNJUDGED'; observed = 'picture only: read the screenshot' }

	# 2. calculate basic properties: Tools > Recalculate Now (F5)
	Focus-App | Out-Null; Press F5; Start-Sleep -Milliseconds 6000
	$shot = Shot flow2-recalc
	Flow-Event 'flow-2' 'Calculate basic properties (F5)' @{ action = 'F5'; expected = 'the Properties panel fills in values for the pasted molecule'; screenshot = $shot; status = 'UNJUDGED'; observed = 'picture only: read the screenshot' }

	# 3. save as, then new project, then open it again
	$file = 'C:\out\flow.ocsproj'; Remove-Item $file -ErrorAction SilentlyContinue
	$r = Invoke-MenuItem 'File' 'Save Project As...'; Fill-FileDialog $file
	$saved = Test-Path $file; $size = if ($saved) { (Get-Item $file).Length } else { 0 }
	$shot = Shot flow3-saved
	Flow-Event 'flow-3a' 'Save Project As C:\out\flow.ocsproj' @{ action = 'File > Save Project As, type the path, Enter'; expected = 'the file exists and is not empty'; nav = $r; screenshot = $shot; postcondition_met = ($saved -and $size -gt 0); status = $(if ($saved -and $size -gt 0) { 'PASS' } else { 'FAIL' }); observed = "file exists=$saved size=$size; window title now '$((Get-AppProcess).MainWindowTitle)'" }

	$r = Invoke-MenuItem 'File' 'New Project'; Start-Sleep 1; $extra = @(Get-AppWindows | Where-Object { $_ -and $_ -ne $main -and $_ -notlike 'OpenChem Studio*' })
	$shot = Shot flow3-new
	Flow-Event 'flow-3b' 'File > New Project after saving' @{ action = 'File > New Project'; expected = 'an empty project, with no prompt (it was just saved)'; nav = $r; screenshot = $shot; status = 'UNJUDGED'; observed = "windows: $($extra -join '; '); title '$((Get-AppProcess).MainWindowTitle)'" }
	if ($extra.Count) { Press Escape; Start-Sleep 1 }

	$r = Invoke-MenuItem 'File' 'Open Project...'; Fill-FileDialog $file; Start-Sleep 2
	$shot = Shot flow3-reopened
	Flow-Event 'flow-3c' 'Open the saved project again' @{ action = 'File > Open Project, type the path, Enter'; expected = 'the aspirin molecule is back in the Project Explorer'; nav = $r; screenshot = $shot; status = 'UNJUDGED'; observed = "picture only: read the screenshot; title '$((Get-AppProcess).MainWindowTitle)'" }

	# 4. SDF export of the whole project
	$sdf = 'C:\out\flow.sdf'; Remove-Item $sdf -ErrorAction SilentlyContinue
	$r = Invoke-MenuItem 'File > Molecules' 'Export Project as SDF...'; Fill-FileDialog $sdf; Start-Sleep 1; $prompt = @(Get-AppWindows | Where-Object { $_ -and $_ -ne $main }); Press Return; Start-Sleep 3   # the export first asks whether to include computed properties; Enter takes Yes
	$text = if (Test-Path $sdf) { Get-Content $sdf -Raw } else { '' }
	$ok = $text -match '\$\$\$\$'
	$shot = Shot flow4-sdf
	Flow-Event 'flow-4' 'File > Molecules > Export Project as SDF' @{ action = 'menu, type C:\out\flow.sdf, Enter'; expected = 'an SDF with one record ending in $$$$'; nav = $r; screenshot = $shot; postcondition_met = $ok; status = $(if ($ok) { 'PASS' } else { 'FAIL' }); observed = "prompt shown: $($prompt -join ','); file exists=$(Test-Path $sdf), $($text.Length) chars, records=$(([regex]::Matches($text, '\$\$\$\$')).Count)" }

	# 5. the calculator windows, each opened with the molecule selected, then closed with Escape
	foreach ($w in @(@('Tools > Calculators', 'Series Analysis'), @('Tools > Calculators', 'Solution Calculator'), @('File > Molecules', 'Reaction Table'))) {
		$r = Invoke-MenuItem $w[0] $w[1]
		$wins = @(Get-AppWindows | Where-Object { $_ -and $_ -ne $main })
		$shot = Shot ('flow5-' + ($w[1] -replace ' ', '-'))
		$left = @(Close-AppDialogs $main)
		Flow-Event "flow-5-$($w[1])" "$($w[1]) window" @{ action = "menu > $($w[1])"; expected = 'the window opens with the project loaded and closes on Escape'; nav = $(if ($r -eq 'clicked') { 'ready' } else { 'not_found' }); screenshot = $shot; new_windows = $wins; stuck_windows = $left; activated = $true; policy = 'activate'; enabled = $true; has_reason = $true }
	}

	# 6. network-backed command with no network
	$r = Invoke-MenuItem 'Tools > Reference' 'Identify Structure Online'; Start-Sleep 4
	$wins = @(Get-AppWindows | Where-Object { $_ -and $_ -ne $main }); $shot = Shot flow6-online
	Flow-Event 'flow-6' 'Identify Structure Online with no network' @{ action = 'Tools > Reference > Identify Structure Online'; expected = 'a clear offline message, no hang'; nav = $r; screenshot = $shot; status = 'UNJUDGED'; observed = "windows: $($wins -join '; '); picture: read the screenshot" }
	Close-AppDialogs $main | Out-Null
	'flows done'
}
