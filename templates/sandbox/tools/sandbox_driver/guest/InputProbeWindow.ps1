# A plain Win32 (WinForms) window that writes down every pointer event it receives, one JSON line each, to
# C:\out\probe-events.jsonl. It is the ground truth for "did the driver's input arrive as a person's would": the
# window knows nothing about the driver. Run it as its own STA process (Probe-Input.ps1 starts it).
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$log = 'C:\out\probe-events.jsonl'
function Note([string]$kind, $x = 0, $y = 0, $extra = @{}) {
	$o = [ordered]@{ t = [int]([Environment]::TickCount); kind = $kind; x = $x; y = $y; mods = "$([Windows.Forms.Control]::ModifierKeys)" }
	foreach ($k in $extra.Keys) { $o[$k] = $extra[$k] }
	Add-Content $log ($o | ConvertTo-Json -Compress)
}
Add-Type -ReferencedAssemblies System.Windows.Forms @'
using System; using System.Windows.Forms;
public class ProbePanel : Panel {
  public Action<int,int,int> OnHWheel;
  protected override void WndProc(ref Message m) {
    if (m.Msg == 0x020E && OnHWheel != null) { int d = (short)((long)m.WParam >> 16 & 0xFFFF); OnHWheel(d, (short)((long)m.LParam & 0xFFFF), (short)(((long)m.LParam >> 16) & 0xFFFF)); }
    base.WndProc(ref m);
  }
}
'@
$f = New-Object Windows.Forms.Form
$f.Text = 'input-probe'; $f.StartPosition = 'Manual'; $f.Location = '100,100'; $f.Size = '760,520'; $f.TopMost = $true
$panel = New-Object ProbePanel; $panel.Location = '10,10'; $panel.Size = '480,480'; $panel.BackColor = 'White'; $panel.AllowDrop = $true
$src = New-Object Windows.Forms.Label; $src.Text = 'DRAG ME'; $src.BackColor = 'LightBlue'; $src.Location = '510,40'; $src.Size = '200,60'
$dst = New-Object Windows.Forms.Label; $dst.Text = 'DROP HERE'; $dst.BackColor = 'LightGreen'; $dst.Location = '510,200'; $dst.Size = '200,60'; $dst.AllowDrop = $true
$btn = New-Object Windows.Forms.Button; $btn.Text = 'button'; $btn.Location = '510,320'; $btn.Size = '200,40'
$f.Controls.AddRange(@($panel, $src, $dst, $btn))
$menu = New-Object Windows.Forms.ContextMenuStrip; [void]$menu.Items.Add('menu-item'); $panel.ContextMenuStrip = $menu
$menu.add_Opening({ Note 'context-menu' })
$menu.Items[0].add_Click({ Note 'menu-item-click' })
$panel.add_MouseMove({ param($s, $e) Note 'move' $e.X $e.Y @{ buttons = "$($e.Button)" } })
$panel.add_MouseDown({ param($s, $e) Note 'down' $e.X $e.Y @{ button = "$($e.Button)"; clicks = $e.Clicks } })
$panel.add_MouseUp({ param($s, $e) Note 'up' $e.X $e.Y @{ button = "$($e.Button)" } })
$panel.add_MouseDoubleClick({ param($s, $e) Note 'doubleclick' $e.X $e.Y @{ button = "$($e.Button)" } })
$panel.add_MouseWheel({ param($s, $e) Note 'wheel' $e.X $e.Y @{ delta = $e.Delta } })
$panel.OnHWheel = [Action[int,int,int]]{ param($d, $x, $y) Note 'hwheel' $x $y @{ delta = $d } }
$panel.add_MouseHover({ Note 'hover' })
$panel.add_MouseEnter({ Note 'enter' })
$panel.add_MouseLeave({ Note 'leave' })
$src.add_MouseDown({ param($s, $e) Note 'drag-start' $e.X $e.Y; [void]$src.DoDragDrop('probe', 'Copy') })
$dst.add_DragEnter({ param($s, $e) $e.Effect = 'Copy'; Note 'drag-enter' })
$dst.add_DragDrop({ Note 'dropped' })
$btn.add_Click({ Note 'button-click' })
$f.add_KeyDown({ param($s, $e) Note 'key' 0 0 @{ key = "$($e.KeyCode)" } })
$f.KeyPreview = $true
Set-Content 'C:\out\probe-ready' ''
[Windows.Forms.Application]::Run($f)
