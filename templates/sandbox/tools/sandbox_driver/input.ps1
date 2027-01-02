# Real mouse and keyboard input plus UI Automation lookup, for use INSIDE the sandbox only.
# Everything that acts goes through SendInput, so Windows delivers it as it would a person's. UI Automation
# only FINDS where things are; it never invokes a control (no InvokePattern), or the test would prove nothing.
# Each step runs in its own process (agent.ps1 uses a job), so state that must last lives in C:\out.
Add-Type -AssemblyName System.Windows.Forms, System.Drawing, UIAutomationClient, UIAutomationTypes
Add-Type @'
using System; using System.Runtime.InteropServices;
public static class RealInput {
  [StructLayout(LayoutKind.Sequential)] struct MOUSE { public int dx, dy, data; public uint flags, time; public IntPtr extra; }
  [StructLayout(LayoutKind.Sequential)] struct KEY { public ushort vk, scan; public uint flags, time; public IntPtr extra; }
  [StructLayout(LayoutKind.Explicit)] struct UNION { [FieldOffset(0)] public MOUSE mouse; [FieldOffset(0)] public KEY key; }
  [StructLayout(LayoutKind.Sequential)] struct INPUT { public uint type; public UNION u; }
  [DllImport("user32.dll", SetLastError = true)] static extern uint SendInput(uint n, INPUT[] i, int size);
  [DllImport("user32.dll")] static extern uint MapVirtualKey(uint code, uint type);
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll")] public static extern uint GetDpiForWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern IntPtr SendMessageTimeout(IntPtr h, uint msg, IntPtr w, IntPtr l, uint flags, uint timeout, out IntPtr result);
  static uint Send(INPUT[] items) { return SendInput((uint)items.Length, items, Marshal.SizeOf(typeof(INPUT))); }
  public static void Mouse(uint flags, int dx, int dy, int data) {
    INPUT i = new INPUT(); i.type = 0; i.u.mouse.flags = flags; i.u.mouse.dx = dx; i.u.mouse.dy = dy; i.u.mouse.data = data;
    if (Send(new INPUT[] { i }) != 1) throw new Exception("the mouse input was refused (error " + Marshal.GetLastWin32Error() + ")");
  }
  public static void Key(ushort vk, bool up, bool extended) {
    INPUT i = new INPUT(); i.type = 1; i.u.key.vk = vk; i.u.key.scan = (ushort)MapVirtualKey(vk, 0);
    i.u.key.flags = (up ? 2u : 0u) | (extended ? 1u : 0u);
    if (Send(new INPUT[] { i }) != 1) throw new Exception("the key was refused (error " + Marshal.GetLastWin32Error() + ")");
  }
  // One UTF-16 unit typed as text (not as a key), so any character arrives as itself
  public static void Unit(char c) {
    INPUT d = new INPUT(); d.type = 1; d.u.key.scan = c; d.u.key.flags = 4;
    INPUT u = new INPUT(); u.type = 1; u.u.key.scan = c; u.u.key.flags = 4 | 2;
    if (Send(new INPUT[] { d, u }) != 2) throw new Exception("the text input was refused");
  }
  // Does the window answer a message within `ms`? A hung UI thread does not.
  public static bool Responds(IntPtr h, uint ms) { IntPtr r; return SendMessageTimeout(h, 0, IntPtr.Zero, IntPtr.Zero, 2 /*SMTO_ABORTIFHUNG*/, ms, out r) != IntPtr.Zero; }
}
'@
[RealInput]::SetProcessDPIAware() | Out-Null

# THE INPUT MODES (Get-InputMode; the default is 'post', measured to do the most without touching the host's cursor):
#   post  window messages to the window under the point. Click, double, right, middle, hover (with a keeper that
#         repeats the move), wheel, horizontal wheel, modifiers and drags all reach the app, including a Chromium view
#         inside it. It cannot do OLE drag-and-drop or show a tooltip, because both read the hardware cursor.
#   touch touch injection. Click, double, drag and OLE drag-and-drop work; a long press is the right click; no hover,
#         wheel, middle button or modifier-with-pointer. Use it for a step that needs drag-and-drop: With-InputMode.
#   mouse the real mouse: everything, including tooltips, but EVERY move jumps the host's cursor (see below), so only
#         while nobody is at the host. Select with a file in C:\out: input-mode-mouse or input-mode-touch.
# The remote-desktop window the sandbox needs copies every guest MOUSE move onto the
# host's cursor (measured: the host cursor jumped to guest position + the window's offset at every move, with the
# window unfocused and at the bottom of the stack), so the person's own mouse was thrown about. Touch injection
# does not move the cursor and produced no jump. Its limits are real: no hover, a long press stands in for a right
# click, no wheel. Create C:\out\input-mode-mouse to use the real mouse (run it only while nobody is at the host).
Add-Type @'
using System; using System.Runtime.InteropServices;
public static class TouchInput {
  [StructLayout(LayoutKind.Sequential)] struct POINT { public int x, y; }
  [StructLayout(LayoutKind.Sequential)] struct RECT { public int l, t, r, b; }
  [StructLayout(LayoutKind.Sequential)] struct PTR { public uint type, id, frame, flags; public IntPtr src, hwnd; public POINT px, hm, pxRaw, hmRaw; public uint time, hist; public int input; public uint keys; public ulong perf; public int btn; }
  [StructLayout(LayoutKind.Sequential)] struct CONTACT { public PTR p; public uint touchFlags, mask; public RECT rc, rcRaw; public uint orient, pressure; }
  [DllImport("user32.dll", SetLastError = true)] static extern bool InitializeTouchInjection(uint n, uint mode);
  [DllImport("user32.dll", SetLastError = true)] static extern bool InjectTouchInput(uint n, [In] CONTACT[] c);
  static bool ready;
  // phase: 0 down, 1 move (update), 2 up
  public static void Point(int x, int y, int phase) {
    if (!ready) { if (!InitializeTouchInjection(1, 1)) throw new Exception("touch injection is not available (error " + Marshal.GetLastWin32Error() + ")"); ready = true; }
    uint[] flags = { 0x10000 | 0x2 | 0x4, 0x20000 | 0x2 | 0x4, 0x40000 };
    CONTACT c = new CONTACT(); c.p.type = 2; c.p.id = 0; c.p.flags = flags[phase]; c.p.px.x = x; c.p.px.y = y;
    c.mask = 2 | 4; c.orient = 90; c.pressure = 32000; c.rc.l = x - 2; c.rc.r = x + 2; c.rc.t = y - 2; c.rc.b = y + 2;
    if (!InjectTouchInput(1, new CONTACT[] { c })) throw new Exception("the touch input was refused (error " + Marshal.GetLastWin32Error() + ")");
  }
}
'@
function Use-Touch { (Get-InputMode) -eq 'touch' }
function Touch-Tap([int]$x, [int]$y, [int]$holdMs = 70, [int]$settleMs = 250) {
	[TouchInput]::Point($x, $y, 0)
	# a contact left without updates times out (error 1460) after about a second, so a long press repeats its position
	try { $t = 0; while ($t -lt $holdMs) { $step = [Math]::Min(100, $holdMs - $t); Start-Sleep -Milliseconds $step; $t += $step; if ($t -lt $holdMs) { [TouchInput]::Point($x, $y, 1) } } } finally { [TouchInput]::Point($x, $y, 2) }
	Start-Sleep -Milliseconds $settleMs
}

# POST mode: the same clicks, drags, hovers and wheel turns sent as window messages to the window under the point.
# Nothing moves the cursor, so the remote-desktop window has nothing to copy to the host; touch cannot hover, wheel or
# drag a dock, and this can. It skips Windows' own input path, so a control that reads the hardware cursor would not
# see it (create C:\out\input-mode-post to select it; C:\out\input-mode-mouse still wins for a real-mouse run).
Add-Type @'
using System; using System.Runtime.InteropServices;
public static class PostInput {
  [StructLayout(LayoutKind.Sequential)] public struct POINT { public int x, y; }
  [DllImport("user32.dll")] static extern IntPtr WindowFromPoint(POINT p);
  [DllImport("user32.dll")] static extern bool ScreenToClient(IntPtr h, ref POINT p);
  [DllImport("user32.dll")] static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
  [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr h, uint f);
  // the window that would receive a real click there, and the point in its client coordinates
  // `target` is the window that holds the mouse capture during a press: a drag sends every move and the release to
  // the window the button went down on, as Windows does, or Qt's dock drag never sees the release and stays "dragging".
  public static IntPtr Send(int x, int y, uint msg, int wparam) { return SendTo(IntPtr.Zero, x, y, msg, wparam); }
  public static IntPtr SendTo(IntPtr target, int x, int y, uint msg, int wparam) {
    POINT p; p.x = x; p.y = y;
    IntPtr h = target != IntPtr.Zero ? target : WindowFromPoint(p);
    if (h == IntPtr.Zero) throw new Exception("no window at " + x + "," + y);
    ScreenToClient(h, ref p);
    IntPtr l = (IntPtr)(((p.y & 0xFFFF) << 16) | (p.x & 0xFFFF));
    if (!PostMessage(h, msg, (IntPtr)wparam, l)) throw new Exception("the window message was refused (error " + Marshal.GetLastWin32Error() + ")");
    return h;
  }
  // WM_MOUSEWHEEL (vertical) or WM_MOUSEHWHEEL (horizontal); `keys` is the MK_* state in the low word
  public static void Wheel(int x, int y, int delta, int keys, bool horizontal) {
    POINT p; p.x = x; p.y = y;
    IntPtr h = WindowFromPoint(p);
    if (h == IntPtr.Zero) throw new Exception("no window at " + x + "," + y);
    IntPtr l = (IntPtr)(((y & 0xFFFF) << 16) | (x & 0xFFFF));   // wheel messages carry SCREEN coordinates
    if (!PostMessage(h, horizontal ? 0x020Eu : 0x020Au, (IntPtr)(((delta & 0xFFFF) << 16) | (keys & 0xFFFF)), l)) throw new Exception("the wheel message was refused (error " + Marshal.GetLastWin32Error() + ")");
  }
}
'@
function Use-Post { (Get-InputMode) -eq 'post' }
# Modifiers are pressed with REAL key events (the keyboard cannot leak to the host) and also carried in the message's
# MK_* flags, because some toolkits read the flags and others ask the keyboard state.
$script:MkFlag = @{ ControlKey = 0x8; ShiftKey = 0x4 }
function Get-MkFlags([string[]]$mods) { $f = 0; foreach ($m in $mods) { if ($script:MkFlag.ContainsKey($m)) { $f = $f -bor $script:MkFlag[$m] } }; $f }
function Hold-Keys([string[]]$mods, [scriptblock]$body) {
	$down = @()
	try { foreach ($m in $mods) { $vk = Get-Vk $m; [RealInput]::Key($vk, $false, $false); $down += $vk }; if ($down.Count) { Start-Sleep -Milliseconds 60 }; & $body }
	finally { [array]::Reverse($down); foreach ($vk in $down) { [RealInput]::Key($vk, $true, $false) } }
}
function Post-Move([int]$x, [int]$y, [int]$keys = 0) { [void][PostInput]::Send($x, $y, 0x0200, $keys) }
function Post-Click([int]$x, [int]$y, [string]$button = 'left', [int]$mk = 0, [switch]$Double, [int]$dwell = 6) {
	$down, $up, $dbl, $btn = switch ($button) { 'right' { 0x0204, 0x0205, 0x0206, 2 } 'middle' { 0x0207, 0x0208, 0x0209, 0x10 } default { 0x0201, 0x0202, 0x0203, 1 } }
	# arrive, then rest briefly with the keeper move so the window has taken the pointer in before the press: a click
	# that follows one lone move closes a nested menu instead of opening it (measured on View > 2D Structure Display)
	Post-Move ($x - 2) ($y - 2) $mk; Start-Sleep -Milliseconds 60
	foreach ($n in 1..$dwell) { Post-Move $x $y $mk; Start-Sleep -Milliseconds 40 }
	[void][PostInput]::Send($x, $y, $down, $btn -bor $mk); Start-Sleep -Milliseconds 80
	[void][PostInput]::Send($x, $y, $up, $mk); Start-Sleep -Milliseconds 80
	if ($Double) {   # what Windows sends for a double click: down, up, DBLCLK, up
		[void][PostInput]::Send($x, $y, $dbl, $btn -bor $mk); Start-Sleep -Milliseconds 60
		[void][PostInput]::Send($x, $y, $up, $mk); Start-Sleep -Milliseconds 80
	}
	Start-Sleep -Milliseconds 200
}
function Post-Drag([int]$x, [int]$y, [int]$x2, [int]$y2, [string]$button = 'left', [int]$mk = 0) {
	$down, $up, $btn = switch ($button) { 'right' { 0x0204, 0x0205, 2 } 'middle' { 0x0207, 0x0208, 0x10 } default { 0x0201, 0x0202, 1 } }
	Post-Move $x $y $mk; Start-Sleep -Milliseconds 150
	$target = [PostInput]::Send($x, $y, $down, $btn -bor $mk); Start-Sleep -Milliseconds 200
	try { foreach ($i in 1..25) { [void][PostInput]::SendTo($target, [int]($x + ($x2 - $x) * $i / 25), [int]($y + ($y2 - $y) * $i / 25), 0x0200, $btn -bor $mk); Start-Sleep -Milliseconds 25 } ; Start-Sleep -Milliseconds 200 }
	finally { [void][PostInput]::SendTo($target, $x2, $y2, $up, $mk); Start-Sleep -Milliseconds 250 }
}

function Get-ScreenSize { $b = [Windows.Forms.Screen]::PrimaryScreen.Bounds; "$($b.Width)x$($b.Height)" }
function Get-Dpi { $d = 0; try { $d = [RealInput]::GetDpiForWindow([RealInput]::GetForegroundWindow()) } catch {}; if ($d) { "$d" } else { 'unknown' } }

# What THIS mode can do, asked before relying on it. A step that needs a capability the mode lacks must say so
# (Assert-Input) instead of quietly doing something else; a silent no-op is how a hover test passes without hovering.
$script:ModeOverride = $null
function Get-InputMode {
	if ($script:ModeOverride) { return $script:ModeOverride }
	if (Test-Path 'C:\out\input-mode-mouse') { return 'mouse' }
	if (Test-Path 'C:\out\input-mode-touch') { return 'touch' }
	'post'
}
# Run a block in another input mode, then go back, even on an error: With-InputMode 'touch' { Drag ... }
function With-InputMode([ValidateSet('post', 'touch', 'mouse')][string]$mode, [scriptblock]$body) {
	$before = $script:ModeOverride; $script:ModeOverride = $mode
	try { & $body } finally { $script:ModeOverride = $before }
}
$script:Caps = @{
	touch = @('click', 'double', 'long-press-right', 'drag', 'dnd', 'modifiers')
	post  = @('click', 'double', 'right', 'middle', 'hover', 'wheel', 'hwheel', 'drag', 'modifiers')   # no 'dnd', 'tooltip'
	mouse = @('click', 'double', 'right', 'middle', 'hover', 'wheel', 'hwheel', 'drag', 'modifiers', 'dnd', 'tooltip', 'leaks-to-host')
}
function Get-InputCaps { $script:Caps[(Get-InputMode)] }
function Assert-Input([string]$cap) { if ((Get-InputCaps) -notcontains $cap) { throw "'$cap' is not possible in input mode '$(Get-InputMode)' (it can: $((Get-InputCaps) -join ', '))" } }

function Move-Mouse([int]$x, [int]$y) {
	if (Use-Post) { Post-Move $x $y; return }
	if (Use-Touch) { throw "a pointer move is not possible in input mode 'touch'" }   # touch has no hover, and a quiet no-op is how a hover test passes without hovering
	$b = [Windows.Forms.Screen]::PrimaryScreen.Bounds
	[RealInput]::Mouse(0x8001, [int][Math]::Ceiling($x * 65535 / ($b.Width - 1)), [int][Math]::Ceiling($y * 65535 / ($b.Height - 1)), 0)
}
# Hover: the pointer arrives and STAYS, so a tooltip's timer can run. Needs a mode with a pointer that moves.
# In post mode the system does not know the pointer is there, so it keeps telling the window the mouse LEFT (the
# real cursor is elsewhere); repeating the move every 40 ms puts it back at once, which is what -Keep does.
function Hover([int]$x, [int]$y, [int]$ms = 1200, [switch]$NoKeep) {
	Assert-Input 'hover'
	Move-Mouse ($x - 3) ($y - 3); Start-Sleep -Milliseconds 100; Move-Mouse $x $y
	if ((Use-Post) -and -not $NoKeep) { $end = (Get-Date).AddMilliseconds($ms); while ((Get-Date) -lt $end) { Start-Sleep -Milliseconds 40; Move-Mouse $x $y } }
	else { Start-Sleep -Milliseconds $ms }
}
# Wait `ms` with the pointer resting at (x, y): in post mode the keeper move is repeated, so the window is not left
# believing the mouse went away (a submenu that a click just opened closes when its parent sees a "leave").
function Rest-Pointer([int]$x, [int]$y, [int]$ms = 400) {
	if (Use-Post) { $end = (Get-Date).AddMilliseconds($ms); while ((Get-Date) -lt $end) { Move-Mouse $x $y; Start-Sleep -Milliseconds 40 } }
	else { Start-Sleep -Milliseconds $ms }
}
function Send-Button([string]$button, [switch]$Up) {
	$flag = @{ left = 2; right = 8; middle = 32 }[$button]
	if ($Up) { $flag *= 2 }
	[RealInput]::Mouse($flag, 0, 0, 0)
}
# Click always releases the button, even when something throws in between. -Mods 'ControlKey','ShiftKey' holds them.
function Click([int]$x, [int]$y, [string]$button = 'left', [string[]]$Mods = @(), [switch]$Double) {
	if ($button -eq 'middle' -and (Use-Touch)) { throw "a middle click is not possible in input mode 'touch'" }
	if (Use-Post) { Hold-Keys $Mods { Post-Click $x $y $button (Get-MkFlags $Mods) -Double:$Double }; return }
	if (Use-Touch) { Hold-Keys $Mods { if ($button -eq 'right') { Touch-Tap $x $y 1300 } else { Touch-Tap $x $y 70 $(if ($Double) { 0 } else { 250 }); if ($Double) { Start-Sleep -Milliseconds 40; Touch-Tap $x $y } } }; return }   # a long press is the touch right click
	Hold-Keys $Mods {
		Move-Mouse $x $y; Start-Sleep -Milliseconds 80
		foreach ($n in 1..($(if ($Double) { 2 } else { 1 }))) { Send-Button $button; try { Start-Sleep -Milliseconds 60 } finally { Send-Button $button -Up }; Start-Sleep -Milliseconds 60 }
	}
	Start-Sleep -Milliseconds 200
}
function Double-Click([int]$x, [int]$y, [string[]]$Mods = @()) { Click $x $y 'left' -Mods $Mods -Double }
function Right-Click([int]$x, [int]$y, [string[]]$Mods = @()) { Click $x $y 'right' -Mods $Mods }
function Middle-Click([int]$x, [int]$y, [string[]]$Mods = @()) { Click $x $y 'middle' -Mods $Mods }
# Wheel: positive delta scrolls up/away (one notch is 120), -Horizontal tilts the wheel. Touch has no wheel.
function Wheel([int]$x, [int]$y, [int]$delta = 120, [string[]]$Mods = @(), [switch]$Horizontal) {
	Assert-Input $(if ($Horizontal) { 'hwheel' } else { 'wheel' })
	if ($Mods.Count) { Assert-Input 'modifiers' }
	if (Use-Post) { Hold-Keys $Mods { Move-Mouse $x $y; Start-Sleep -Milliseconds 60; [PostInput]::Wheel($x, $y, $delta, (Get-MkFlags $Mods), [bool]$Horizontal); Start-Sleep -Milliseconds 150 } }
	else { Hold-Keys $Mods { Move-Mouse $x $y; Start-Sleep -Milliseconds 60; [RealInput]::Mouse($(if ($Horizontal) { 0x1000 } else { 0x0800 }), 0, 0, $delta); Start-Sleep -Milliseconds 150 } }
	Start-Sleep -Milliseconds 250
}
function Drag([int]$x, [int]$y, [int]$x2, [int]$y2, [string]$button = 'left', [string[]]$Mods = @()) {
	if (Use-Post) { Hold-Keys $Mods { Post-Drag $x $y $x2 $y2 $button (Get-MkFlags $Mods) }; return }
	if (Use-Touch) {
		if ($button -ne 'left') { throw "only a left drag is possible in input mode 'touch'" }
		Hold-Keys $Mods {
		[TouchInput]::Point($x, $y, 0)
		try { Start-Sleep -Milliseconds 250; foreach ($i in 1..25) { [TouchInput]::Point([int]($x + ($x2 - $x) * $i / 25), [int]($y + ($y2 - $y) * $i / 25), 1); Start-Sleep -Milliseconds 25 }; Start-Sleep -Milliseconds 200 } finally { [TouchInput]::Point($x2, $y2, 2); Start-Sleep -Milliseconds 250 }
		}
		return
	}
	Hold-Keys $Mods {
		Move-Mouse $x $y; Start-Sleep -Milliseconds 150
		Send-Button $button
		try {
			Start-Sleep -Milliseconds 200
			foreach ($i in 1..25) { Move-Mouse ($x + ($x2 - $x) * $i / 25) ($y + ($y2 - $y) * $i / 25); Start-Sleep -Milliseconds 25 }
			Start-Sleep -Milliseconds 300
		} finally { Send-Button $button -Up; Start-Sleep -Milliseconds 200 }
	}
}

function Get-Vk([string]$key) { [uint16][Windows.Forms.Keys]$key }
function Press([string]$key, [int]$hold = 80) {
	$vk = Get-Vk $key; $ext = $vk -ge 33 -and $vk -le 46
	[RealInput]::Key($vk, $false, $ext)
	try { Start-Sleep -Milliseconds $hold } finally { [RealInput]::Key($vk, $true, $ext) }
	Start-Sleep -Milliseconds 150
}
# Chord 'ControlKey','ShiftKey','K' : all down in order, all up in reverse, even on an error
function Chord([string[]]$keys) {
	$down = @()
	try { foreach ($k in $keys) { $vk = Get-Vk $k; [RealInput]::Key($vk, $false, ($vk -ge 33 -and $vk -le 46)); $down += $vk; Start-Sleep -Milliseconds 40 } ; Start-Sleep -Milliseconds 80 }
	finally { [array]::Reverse($down); foreach ($vk in $down) { [RealInput]::Key($vk, $true, ($vk -ge 33 -and $vk -le 46)) }; Start-Sleep -Milliseconds 200 }
}
function Type-Text([string]$text) { foreach ($c in $text.ToCharArray()) { [RealInput]::Unit($c); Start-Sleep -Milliseconds 15 } }
# The guest's OWN clipboard (clipboard redirection to the host is off); paste with Chord ControlKey,V
function Set-GuestClipboard([string]$text) { cmd.exe /c "echo|set /p=$text| clip" | Out-Null }   # the job is not STA, so Set-Clipboard throws; clip.exe has no such need

function Shot([string]$name) {
	$b = [Windows.Forms.Screen]::PrimaryScreen.Bounds
	$picture = New-Object Drawing.Bitmap $b.Width, $b.Height
	$g = [Drawing.Graphics]::FromImage($picture)
	$g.CopyFromScreen($b.Location, [Drawing.Point]::Empty, $b.Size)
	$picture.Save("C:\out\$name.png"); $g.Dispose(); $picture.Dispose()
	"C:\out\$name.png"
}

# ---- the project (sandbox-project.json, copied to C:\share\project.json by sandbox.ps1) ----
function Get-Project { if (-not $script:Project) { $script:Project = Get-Content C:\share\project.json -Raw | ConvertFrom-Json }; $script:Project }

# ---- application state (the PID is kept in C:\out\app.pid by guest\Start-App.ps1) ----
function Get-AppProcess { $f = 'C:\out\app.pid'; if (Test-Path $f) { Get-Process -Id ([int](Get-Content $f)) -ErrorAction SilentlyContinue } }
function Test-Foreground { $p = Get-AppProcess; if (-not $p) { return $false }; $pid2 = 0; [RealInput]::GetWindowThreadProcessId([RealInput]::GetForegroundWindow(), [ref]$pid2) | Out-Null; $pid2 -eq $p.Id }

# ---- UI Automation: find, never invoke ----
# Returns every visible element of the app's process matching the filters. The caller decides what
# to do with 0 (not found), 1 (click it) or several (AMBIGUOUS: do not guess).
function Find-Ui([string]$Name = $null, [string]$Type = $null, $Root = $null, [switch]$Exact, [int]$Max = 400) {
	$p = Get-AppProcess
	if (-not $p) { throw 'the application is not running' }
	$cond = New-Object Windows.Automation.PropertyCondition ([Windows.Automation.AutomationElement]::ProcessIdProperty), $p.Id
	$scope = if ($Root) { $Root } else { [Windows.Automation.AutomationElement]::RootElement }
	# Qt builds its accessibility tree lazily: the first query right after start-up can fail with "Unrecognized error"
	$all = $null
	foreach ($attempt in 1..3) {
		try { $all = $scope.FindAll([Windows.Automation.TreeScope]::Descendants, $cond); break } catch { if ($attempt -eq 3) { throw }; Start-Sleep -Milliseconds 700 }
	}
	$found = @()
	foreach ($e in $all) {
		if ($found.Count -ge $Max) { break }
		$c = $e.Current
		if ($c.IsOffscreen) { continue }
		$r = $c.BoundingRectangle
		if ($r.IsEmpty -or $r.Width -lt 1 -or $r.Height -lt 1) { continue }
		if ($Type -and $c.ControlType.ProgrammaticName -ne "ControlType.$Type") { continue }
		if ($Name) {
			# label_of() in the app drops a trailing ellipsis that the menu itself shows ("Open Project..."), so an
			# exact match ignores a trailing "..." or the ellipsis character on both sides
			$clean = ($c.Name -replace '&', '')
			if ($Exact) { if (($clean -replace '(\.\.\.|\u2026)$', '') -ne ($Name -replace '(\.\.\.|\u2026)$', '')) { continue } } elseif ($clean -notlike "*$Name*") { continue }
		}
		$found += [pscustomobject]@{ Name = $c.Name; Type = $c.ControlType.ProgrammaticName -replace 'ControlType\.', ''; Enabled = $c.IsEnabled
			X = [int]($r.X + $r.Width / 2); Y = [int]($r.Y + $r.Height / 2); W = [int]$r.Width; H = [int]$r.Height; Element = $e }
	}
	$found
}
# Centre of the element's clickable point when it exposes one, else the middle of its rectangle
function Get-ClickPoint($hit) {
	try { $pt = $hit.Element.GetClickablePoint(); return @([int]$pt.X, [int]$pt.Y) } catch { return @($hit.X, $hit.Y) }
}
# Click an element found by Find-Ui, refusing to guess. Returns a result object, never throws for a bad target.
function Click-Ui([string]$Name, [string]$Type = $null) {
	$hits = @(Find-Ui -Name $Name -Type $Type -Exact)
	if ($hits.Count -eq 0) { return [pscustomobject]@{ result = 'not_found'; name = $Name } }
	if ($hits.Count -gt 1) { return [pscustomobject]@{ result = 'ambiguous'; name = $Name; count = $hits.Count } }
	if (-not $hits[0].Enabled) { return [pscustomobject]@{ result = 'disabled'; name = $Name } }
	if (-not (Test-Foreground)) { return [pscustomobject]@{ result = 'not_foreground'; name = $Name } }
	$pt = Get-ClickPoint $hits[0]
	Click $pt[0] $pt[1]
	[pscustomobject]@{ result = 'clicked'; name = $Name; x = $pt[0]; y = $pt[1] }
}

# Bring the app's main window to the front. SetForegroundWindow from a background process is often refused,
# so the fallback is what a person does: click the window's own title bar (harmless: it only activates).
function Focus-App {
	$p = Get-AppProcess
	if (-not $p) { return $false }
	$p.Refresh(); [RealInput]::SetForegroundWindow($p.MainWindowHandle) | Out-Null
	Start-Sleep -Milliseconds 300
	if (Test-Foreground) { return $true }
	$el = [Windows.Automation.AutomationElement]::FromHandle($p.MainWindowHandle)
	$r = $el.Current.BoundingRectangle
	Click ([int]($r.X + $r.Width / 2)) ([int]($r.Y + 14))
	Start-Sleep -Milliseconds 300
	Test-Foreground
}
