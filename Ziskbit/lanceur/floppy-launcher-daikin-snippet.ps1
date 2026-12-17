# Insert this block after the existing $itemLights.Add_Click({...}) handler
# in C:\FloppyAlpha\floppy-launcher.ps1.
$itemDaikin = [System.Windows.Forms.ToolStripMenuItem]::new("Climatisation...")
$menu.Items.Insert($menu.Items.IndexOf($itemLights) + 1, $itemDaikin)
$itemDaikin.Add_Click({
    try {
        $guiPath = Join-Path $script:Dossier 'scripts\dashboard\daikin_controller.py'
        $pythonw = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\pythonw.exe'
        if (-not (Test-Path -LiteralPath $guiPath)) { throw "Interface Daikin introuvable : $guiPath" }
        if (-not (Test-Path -LiteralPath $pythonw)) {
            $pythonCommand = Get-Command 'pythonw.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($pythonCommand) { $pythonw = $pythonCommand.Source } else { throw 'pythonw.exe est introuvable.' }
        }
        Start-Process -FilePath $pythonw -ArgumentList ('"{0}"' -f $guiPath) -WorkingDirectory $script:Dossier
    } catch {
        Write-Log "  -> ERREUR interface Daikin : $($_.Exception.Message)"
        [System.Windows.Forms.MessageBox]::Show($_.Exception.Message, 'Climatisation', 'OK', 'Error') | Out-Null
    }
})
