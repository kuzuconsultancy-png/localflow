# Create a silent auto-start entry for LocalFlow in the Windows Startup folder.
# Run once (double-click install-autostart.bat). LocalFlow then launches with
# no console window every time you log in. To undo: press Win+R, type
# shell:startup, and delete LocalFlow.lnk.

$ErrorActionPreference = 'Stop'
$projDir = $PSScriptRoot

# Locate a windowless Python launcher (pythonw.exe) next to python.exe.
$py = (& python -c "import sys; print(sys.executable)").Trim()
$pyw = Get-ChildItem (Split-Path $py) -Filter 'pythonw*.exe' -ErrorAction SilentlyContinue |
       Select-Object -First 1 -ExpandProperty FullName
if (-not $pyw) {
    $pyw = $py
    Write-Warning 'pythonw.exe not found; using python.exe (a console window will appear at login).'
}

$lnk = Join-Path ([Environment]::GetFolderPath('Startup')) 'LocalFlow.lnk'
$shell = New-Object -ComObject WScript.Shell
$sc = $shell.CreateShortcut($lnk)
$sc.TargetPath = $pyw
$sc.Arguments = '-m localflow'
$sc.WorkingDirectory = $projDir
$sc.WindowStyle = 7          # minimized (pythonw has no window anyway)
$sc.Description = 'LocalFlow local dictation'
$sc.Save()

Write-Host "Installed auto-start:"
Write-Host "  shortcut : $lnk"
Write-Host "  runs     : `"$pyw`" -m localflow"
Write-Host "  in       : $projDir"
Write-Host ""
Write-Host "LocalFlow will now start silently at every login."
Write-Host "To start it right now without rebooting, double-click run.bat."
