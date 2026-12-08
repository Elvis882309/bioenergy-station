param([Parameter(Mandatory=$true)][string]$Dest)
$ErrorActionPreference = 'Stop'
$shell = New-Object -ComObject WScript.Shell
$desktop = [Environment]::GetFolderPath('Desktop')
$programs = [Environment]::GetFolderPath('Programs')
$startMenu = Join-Path $programs '生物能源试验站'
New-Item -ItemType Directory -Force -Path $startMenu | Out-Null
$target = Join-Path $Dest 'BioenergyStation.exe'
$icon = "$target,0"
if (!(Test-Path -LiteralPath $target)) { throw "Missing executable: $target" }

foreach ($lnkPath in @((Join-Path $desktop '生物能源试验站.lnk'), (Join-Path $startMenu '生物能源试验站.lnk'))) {
  $lnk = $shell.CreateShortcut($lnkPath)
  $lnk.TargetPath = $target
  $lnk.WorkingDirectory = $Dest
  $lnk.IconLocation = $icon
  $lnk.Description = '生物能源试验站 · 站长版（离线）'
  $lnk.Save()
}

$uninstall = Join-Path $Dest 'uninstall.cmd'
$lnk = $shell.CreateShortcut((Join-Path $startMenu '卸载生物能源试验站.lnk'))
$lnk.TargetPath = $uninstall
$lnk.WorkingDirectory = $Dest
$lnk.IconLocation = "$env:SystemRoot\System32\shell32.dll,131"
$lnk.Description = '卸载生物能源试验站'
$lnk.Save()

$key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\BioenergyStation'
New-Item -Path $key -Force | Out-Null
Set-ItemProperty -Path $key -Name DisplayName -Value '生物能源试验站（站长版）'
Set-ItemProperty -Path $key -Name DisplayVersion -Value '1.0.0'
Set-ItemProperty -Path $key -Name Publisher -Value 'Elvis'
Set-ItemProperty -Path $key -Name InstallLocation -Value $Dest
Set-ItemProperty -Path $key -Name UninstallString -Value ('cmd /c "' + $uninstall + '"')
Set-ItemProperty -Path $key -Name NoModify -Value 1 -Type DWord
Set-ItemProperty -Path $key -Name NoRepair -Value 1 -Type DWord
Write-Host "Shortcuts and uninstall entry created."
