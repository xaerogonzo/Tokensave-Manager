# Input fidelity probe: runs every kind of pointer action the driver offers against InputProbeWindow and reports,
# per action, what the window RECEIVED. Test-InputFidelity -Mode post|touch|mouse (mouse moves the host's cursor: only
# while nobody is at the host). Source it after input.ps1: it defines Start-InputProbe and Test-InputFidelity.
function Start-InputProbe {
	Remove-Item C:\out\probe-events.jsonl, C:\out\probe-ready -ErrorAction SilentlyContinue
	$p = Start-Process powershell -ArgumentList '-NoProfile', '-STA', '-ExecutionPolicy', 'Bypass', '-File', 'C:\share\guest\InputProbeWindow.ps1' -PassThru
	$until = (Get-Date).AddSeconds(30)
	while (-not (Test-Path C:\out\probe-ready)) { if ((Get-Date) -gt $until) { throw 'the probe window did not open' }; Start-Sleep -Milliseconds 300 }
	Start-Sleep -Milliseconds 800
	$p
}
function Get-ProbeEvents { if (Test-Path C:\out\probe-events.jsonl) { @(Get-Content C:\out\probe-events.jsonl | ForEach-Object { $_ | ConvertFrom-Json }) } else { @() } }
function Measure-Action([string]$name, [scriptblock]$act) {
	Remove-Item C:\out\probe-events.jsonl -ErrorAction SilentlyContinue
	$err = ''
	try { & $act } catch { $err = $_.Exception.Message }
	Start-Sleep -Milliseconds 400
	$ev = @(Get-ProbeEvents)
	# one token per distinct event: kind, then its button, wheel delta and held modifiers when it has them (down.Left.Control),
	# with a count when it repeated. host/sbx_input.py judges these tokens; this file only reports what arrived.
	$kinds = ($ev | ForEach-Object {
		$t = $_.kind
		if ($_.button) { $t += ".$($_.button)" }
		if ($null -ne $_.delta) { $t += ".$($_.delta)" }
		if ($_.mods -and $_.mods -ne 'None') { $t += ".$(($_.mods -replace ', ', '+'))" }
		$t
	} | Group-Object | ForEach-Object { if ($_.Count -gt 1) { "$($_.Name)x$($_.Count)" } else { $_.Name } }) -join ' '
	[pscustomobject]@{ action = $name; refused = $err; received = $kinds; events = $ev }
}
function Test-InputFidelity([ValidateSet('post', 'touch', 'mouse')][string]$Mode = 'post') { With-InputMode $Mode { Invoke-InputFidelity } }
function Invoke-InputFidelity {
	$p = Start-InputProbe
	try {
		$w = [Windows.Automation.AutomationElement]::RootElement.FindFirst([Windows.Automation.TreeScope]::Children, (New-Object Windows.Automation.PropertyCondition ([Windows.Automation.AutomationElement]::NameProperty), 'input-probe'))
		$r = $w.Current.BoundingRectangle
		$ox = [int]$r.X + 8; $oy = [int]$r.Y + 31        # the panel's client origin is about here; the probe reports its own coordinates
		$cx = $ox + 10 + 240; $cy = $oy + 10 + 240       # panel centre
		Click ($r.X + 60) ($r.Y + 12) | Out-Null         # focus the window by its title bar
		$rows = @()
		$rows += Measure-Action 'move'          { Move-Mouse $cx $cy; Move-Mouse ($cx + 20) ($cy + 10) }
		$rows += Measure-Action 'hover 1.5 s'   { Hover $cx $cy 1500 }
		$rows += Measure-Action 'left click'    { Click $cx $cy }
		$rows += Measure-Action 'double click'  { Double-Click $cx $cy }
		$rows += Measure-Action 'middle click'  { Middle-Click $cx $cy }
		$rows += Measure-Action 'ctrl+click'    { Click $cx $cy 'left' -Mods 'ControlKey' }
		$rows += Measure-Action 'shift+click'   { Click $cx $cy 'left' -Mods 'ShiftKey' }
		$rows += Measure-Action 'wheel up'      { Wheel $cx $cy 120 }
		$rows += Measure-Action 'wheel down x3' { Wheel $cx $cy -120; Wheel $cx $cy -120; Wheel $cx $cy -120 }
		$rows += Measure-Action 'ctrl+wheel'    { Wheel $cx $cy 120 -Mods 'ControlKey' }
		$rows += Measure-Action 'h-wheel'       { Wheel $cx $cy 120 -Horizontal }
		$rows += Measure-Action 'drag in panel' { Drag ($cx - 50) ($cy - 50) ($cx + 80) ($cy + 60) }
		$rows += Measure-Action 'right drag'    { Drag ($cx - 50) ($cy - 50) ($cx + 80) ($cy + 60) 'right' }
		$sx = [int]$r.X + 8 + 510 + 100; $sy = [int]$r.Y + 31 + 40 + 30; $dx = $sx; $dy = [int]$r.Y + 31 + 200 + 30
		$rows += Measure-Action 'drag and drop (OLE)' { Drag $sx $sy $dx $dy }
		$rows += Measure-Action 'right click (menu opens)' { Right-Click $cx $cy }
		$rows += Measure-Action 'click the menu item' { Click ($cx + 30) ($cy + 14) }
		$rows += Measure-Action 'button click'  { Click ([int]$r.X + 8 + 510 + 100) ([int]$r.Y + 31 + 320 + 20) }
		[pscustomobject]@{ mode = (Get-InputMode); caps = (Get-InputCaps) -join ','; screen = (Get-ScreenSize); rows = ($rows | ForEach-Object { [pscustomobject]@{ action = $_.action; refused = $_.refused; received = $_.received } }) }
	} finally { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue }
}
