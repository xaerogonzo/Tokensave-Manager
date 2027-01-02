# Phase-4 probe: does UI Automation describe this Qt app well enough to crawl menus with?
# Read only: it lists what UIA can see. The answer decides between UIA lookup and keyboard navigation.
. C:\share\guest\Check-App.ps1
"health: $(Check-App)"
$all = @(Find-Ui -Max 2000)
"visible elements: $($all.Count)"
"by type:"; $all | Group-Object Type | Sort-Object Count -Descending | ForEach-Object { "  {0,-14} {1}" -f $_.Name, $_.Count }
"menu bar items:"; $all | Where-Object { $_.Type -eq 'MenuItem' } | Select-Object -First 20 | ForEach-Object { "  '{0}' enabled={1} at {2},{3}" -f $_.Name, $_.Enabled, $_.X, $_.Y }
"buttons (first 15):"; $all | Where-Object { $_.Type -eq 'Button' } | Select-Object -First 15 | ForEach-Object { "  '{0}' at {1},{2}" -f $_.Name, $_.X, $_.Y }
"windows:"; $all | Where-Object { $_.Type -in 'Window', 'Pane' } | Select-Object -First 15 | ForEach-Object { "  {0} '{1}' {2}x{3}" -f $_.Type, $_.Name, $_.W, $_.H }
Shot probe-ui | Out-Null
