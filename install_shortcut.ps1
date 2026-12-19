param(
    [switch]$AutoStart
)

$RepoDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$VbsPath = Join-Path $RepoDir "launch_miso.vbs"
$WshShell = New-Object -ComObject WScript.Shell

$DesktopDir = [Environment]::GetFolderPath("Desktop")
$DesktopLnk = Join-Path $DesktopDir "Miso Companion.lnk"
$Shortcut = $WshShell.CreateShortcut($DesktopLnk)
$Shortcut.TargetPath = "wscript.exe"
$Shortcut.Arguments = "`"$VbsPath`""
$Shortcut.WorkingDirectory = $RepoDir
$Shortcut.Description = "Miso - 3D AI Desktop Companion"
$Shortcut.Save()
Write-Host "Created Desktop shortcut: $DesktopLnk"

if ($AutoStart) {
    $StartupDir = [Environment]::GetFolderPath("Startup")
    $StartupLnk = Join-Path $StartupDir "Miso Companion.lnk"
    $StartShortcut = $WshShell.CreateShortcut($StartupLnk)
    $StartShortcut.TargetPath = "wscript.exe"
    $StartShortcut.Arguments = "`"$VbsPath`""
    $StartShortcut.WorkingDirectory = $RepoDir
    $StartShortcut.Description = "Miso - 3D AI Desktop Companion"
    $StartShortcut.Save()
    Write-Host "Created Windows Startup shortcut: $StartupLnk"
}
