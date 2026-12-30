# Stops the programs that start_ultron.cmd started: the service, n8n, the local model and Discord.
# stop_ultron.cmd runs this. Each one is found by its log file, then everything it started itself.
$all = Get-CimInstance Win32_Process -Property ProcessId, ParentProcessId, Name, CommandLine, CreationDate
$found = New-Object System.Collections.ArrayList
foreach ($one in $all) {
    # Also the start itself, if Ultron is closed while it is still starting.
    if ($one.Name -eq 'cmd.exe' -and $one.CommandLine -match 'storage\\logs\\(ollama|service|n8n|discord)\.log|start_ultron\.cmd"? +hidden') { [void]$found.Add($one) }
}
for ($i = 0; $i -lt $found.Count; $i++) {
    foreach ($one in $all) {
        # Windows uses numbers again, so a real child is also younger than its parent.
        if ($one.ParentProcessId -eq $found[$i].ProcessId -and $one.CreationDate -ge $found[$i].CreationDate) { [void]$found.Add($one) }
    }
}
foreach ($one in $found) { Stop-Process -Id $one.ProcessId -Force -ErrorAction SilentlyContinue }
