param([Parameter(Mandatory=$true)][string]$Dest)
$ErrorActionPreference = 'SilentlyContinue'
# %~dp0 always ends with a backslash; normalize before use.
$Dest = $Dest.TrimEnd('\')
$desktop = [Environment]::GetFolderPath('Desktop')
$programs = [Environment]::GetFolderPath('Programs')
Remove-Item -LiteralPath (Join-Path $desktop '生物能源试验站.lnk') -Force
Remove-Item -LiteralPath (Join-Path $programs '生物能源试验站') -Recurse -Force
Remove-Item -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\BioenergyStation' -Recurse -Force
# Folder cleanup is handled by uninstall.cmd via a detached helper batch.
