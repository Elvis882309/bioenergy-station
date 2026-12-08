param(
  [string]$Python = 'C:\Users\绿皮车\Desktop\PyADM1ODE-demo\app\PyADM1ODE\.venv\Scripts\python.exe',
  [string]$IconPython = 'C:\Users\绿皮车\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe',
  [string]$OutputDir = 'D:\AI工作台\01_Codex\Windows项目\农客松\发布\离线版-站长版',
  [string]$BuildRoot = 'D:\bioenergy-build',
  [string]$SevenZip = 'D:\AI工作台\06_其他AI\ds harness\aigc\.work\7zr.exe',
  [string]$Sfx = 'D:\AI工作台\06_其他AI\ds harness\aigc\.work\7zextra\7zsd_All.sfx',
  [switch]$SkipPyInstaller
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot -Parent
Write-Host "Repo: $repo"
if (!(Test-Path -LiteralPath $Python)) { throw "Python not found: $Python" }
if (!(Test-Path -LiteralPath (Join-Path $repo 'webdemo\app.py'))) { throw "app.py not found under $repo" }

$dist = Join-Path $BuildRoot 'dist'
$work = Join-Path $BuildRoot 'work'
$spec = Join-Path $BuildRoot 'spec'
$assets = Join-Path $BuildRoot 'assets'
$stage = Join-Path $BuildRoot 'out'
$clean = @($spec, $assets, $stage, $OutputDir)
if (!$SkipPyInstaller) { $clean += @($dist, $work) }
foreach ($p in $clean) {
  if (Test-Path -LiteralPath $p) { Remove-Item -LiteralPath $p -Recurse -Force }
  New-Item -ItemType Directory -Force -Path $p | Out-Null
}
foreach ($p in @($dist, $work, $stage)) { New-Item -ItemType Directory -Force -Path $p | Out-Null }

# ---- icon ----
$icon = Join-Path $assets 'icon.ico'
$iconPng = Join-Path $assets 'icon.png'
if (Test-Path -LiteralPath $IconPython) {
  & $IconPython (Join-Path $PSScriptRoot 'make_icon.py') $icon $iconPng
  if ($LASTEXITCODE -ne 0) { throw 'Icon generation failed' }
} else {
  Write-Host 'WARN: icon python missing; building without icon'
}

$hidden = @(
  'uvicorn.logging','uvicorn.loops','uvicorn.loops.auto','uvicorn.protocols',
  'uvicorn.protocols.http','uvicorn.protocols.http.auto','uvicorn.protocols.http.h11_impl',
  'uvicorn.protocols.websockets','uvicorn.protocols.websockets.auto',
  'uvicorn.lifespan','uvicorn.lifespan.on','uvicorn.lifespan.off','uvicorn.protocols.utils',
  'pandas'
)
$exclude = @('pyadm1','pyadm1ode_calibration','pyadm1ode_estimation','juliacall','torch','matplotlib',
             'IPython','pytest','notebook','jupyter','sqlalchemy')

$args = @(
  '-m','PyInstaller','--noconfirm','--clean','--windowed','--onedir',
  '--name','BioenergyStation',
  '--distpath',$dist,'--workpath',$work,'--specpath',$spec,
  '--paths',$repo,'--paths',(Join-Path $repo 'webdemo')
)
if (Test-Path -LiteralPath $icon) { $args += @('--icon',$icon) }
$args += @('--add-data', ((Join-Path $repo 'webdemo') + ':webdemo'))
$args += @('--add-data', ((Join-Path $repo 'data') + ':data'))
$args += @('--add-data', ((Join-Path $repo 'pyadm1') + ':pyadm1'))
$args += @('--add-data', ((Join-Path $repo 'pyadm1ode_calibration') + ':pyadm1ode_calibration'))
$args += @('--add-data', ((Join-Path $repo 'pyadm1ode_estimation') + ':pyadm1ode_estimation'))
if (Test-Path -LiteralPath $icon) { $args += @('--add-data', ($icon + ':.')) }
foreach ($h in $hidden) { $args += @('--hidden-import',$h) }
foreach ($e in $exclude) { $args += @('--exclude-module',$e) }
$args += (Join-Path $PSScriptRoot 'launcher.py')

$appDir = Join-Path $dist 'BioenergyStation'
if (-not ($SkipPyInstaller -and (Test-Path -LiteralPath (Join-Path $appDir 'BioenergyStation.exe')))) {
  Write-Host 'Running PyInstaller (this can take a few minutes)...'
  & $Python @args
  if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit $LASTEXITCODE" }
} else {
  Write-Host 'SkipPyInstaller: reusing existing dist folder.'
}
if (!(Test-Path -LiteralPath (Join-Path $appDir 'BioenergyStation.exe'))) { throw 'PyInstaller output missing' }
$appSize = (Get-ChildItem -LiteralPath $appDir -Recurse -File | Measure-Object Length -Sum).Sum
Write-Host ("App folder: {0} ({1:N0} MB)" -f $appDir, ($appSize / 1MB))

# ---- portable zip (ASCII staging, then move) ----
$zipStage = Join-Path $stage 'portable.zip'
Compress-Archive -Path (Join-Path $appDir '*') -DestinationPath $zipStage -CompressionLevel Optimal
$zipPath = Join-Path $OutputDir '生物能源试验站-站长版-便携版.zip'
Move-Item -LiteralPath $zipStage -Destination $zipPath -Force
Write-Host ("Portable zip: {0} ({1:N0} MB)" -f $zipPath, ((Get-Item $zipPath).Length / 1MB))

# ---- installer payload ----
$payload = Join-Path $BuildRoot 'payload'
if (Test-Path -LiteralPath $payload) { Remove-Item -LiteralPath $payload -Recurse -Force }
$payloadApp = Join-Path $payload 'app'
New-Item -ItemType Directory -Force -Path $payloadApp | Out-Null
robocopy $appDir $payloadApp /E /NFL /NDL /NJH /NJS /NP | Out-Null
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'install.cmd') -Destination $payload -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'install-shortcuts.ps1') -Destination $payload -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'uninstall.cmd') -Destination $payload -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'uninstall.ps1') -Destination $payload -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'README-离线版.md') -Destination (Join-Path $payload 'README-offline.txt') -Force
$readmeTxt = Join-Path $payload 'README-offline.txt'
$text = [IO.File]::ReadAllText($readmeTxt, [Text.Encoding]::UTF8)
[IO.File]::WriteAllText($readmeTxt, $text, (New-Object System.Text.UTF8Encoding($true)))

# ---- single-file installer: 7zSD SFX (preferred), IExpress fallback ----
$setupStage = Join-Path $stage 'Setup.exe'
$built = $false
if ((Test-Path -LiteralPath $Sfx)) {
  $archive = Join-Path $stage 'payload.7z'
  if (Test-Path -LiteralPath $archive) { Remove-Item -LiteralPath $archive -Force }
  & $Python (Join-Path $PSScriptRoot 'make_payload_7z.py') $payload $archive
  if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $archive)) { throw "7z archive failed (exit $LASTEXITCODE)" }
  $sfxConfig = Join-Path $stage 'sfx_config.txt'
  $configText = ";!@Install@!UTF-8!`r`nTitle=`"Bioenergy Station`"`r`nGUIMode=`"2`"`r`nRunProgram=`"install.cmd`"`r`n;!@InstallEnd@!`r`n"
  [IO.File]::WriteAllText($sfxConfig, $configText, (New-Object System.Text.UTF8Encoding($false)))
  $out = [IO.File]::Create($setupStage)
  try {
    foreach ($part in @($Sfx, $sfxConfig, $archive)) {
      $bytes = [IO.File]::ReadAllBytes($part)
      $out.Write($bytes, 0, $bytes.Length)
    }
  } finally { $out.Close() }
  if ((Test-Path -LiteralPath $setupStage) -and ((Get-Item $setupStage).Length -gt 1MB)) { $built = $true }
}

if (!$built) {
  Write-Host 'WARN: 7zSD sfx not available; trying IExpress fallback.'
  if (Test-Path -LiteralPath $setupStage) { Remove-Item -LiteralPath $setupStage -Force }
  $sedPath = Join-Path $stage 'iexpress.sed'
  $files = Get-ChildItem -LiteralPath $payload -Recurse -File | ForEach-Object {
    $_.FullName.Substring($payload.Length).TrimStart('\')
  }
  $sed = @"
[Version]
Class=IEXPRESS
SEDVersion=3
[Options]
PackagePurpose=InstallApp
ShowInstallProgramWindow=0
HideExtractAnimation=1
UseLongFileName=1
InsideCompressed=0
CAB_FixedSize=0
CAB_ResvCodeSigning=0
RebootMode=N
InstallPrompt=
DisplayLicense=
FinishMessage=
TargetName=$setupStage
FriendlyName=Bioenergy Station
AppLaunched=install.cmd
PostInstallCmd=<None>
AdminQuietInstCmd=
UserQuietInstCmd=
SourceFiles=SourceFiles
[SourceFiles]
SourceFiles0=$payload\
[SourceFiles0]

"@
  $sed += ($files -join "`r`n") + "`r`n"
  [IO.File]::WriteAllText($sedPath, $sed, [Text.Encoding]::ASCII)
  $iexpress = Join-Path $env:SystemRoot 'System32\iexpress.exe'
  $proc = Start-Process -FilePath $iexpress -ArgumentList @('/N','/Q',$sedPath) -Wait -PassThru -WindowStyle Hidden
  Write-Host "IExpress exit: $($proc.ExitCode)"
}

if (Test-Path -LiteralPath $setupStage) {
  $setupPath = Join-Path $OutputDir '生物能源试验站-站长版-Setup.exe'
  Move-Item -LiteralPath $setupStage -Destination $setupPath -Force
  Write-Host ("Installer: {0} ({1:N0} MB)" -f $setupPath, ((Get-Item $setupPath).Length / 1MB))
} else {
  Write-Host 'WARN: no single-file installer; writing a portable installer folder instead.'
  $fallback = Join-Path $OutputDir '生物能源试验站-站长版-安装包'
  New-Item -ItemType Directory -Force -Path $fallback | Out-Null
  robocopy $payload $fallback /E /NFL /NDL /NJH /NJS /NP | Out-Null
  $cmd = "@echo off`r`ncall `"%~dp0install.cmd`"`r`n"
  [IO.File]::WriteAllText((Join-Path $fallback '安装.cmd'), $cmd, [Text.Encoding]::Default)
}

# ---- manifest ----
$lines = @()
$lines += "Build: " + (Get-Date).ToString('yyyy-MM-dd HH:mm:ss zzz')
$lines += "Repo: $repo"
$lines += "App: $appDir"
foreach ($f in (Get-ChildItem -LiteralPath $OutputDir -File | Sort-Object Name)) {
  $hash = (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash.ToLower()
  $lines += ("{0}`t{1:N0} bytes`t{2}" -f $f.Name, $f.Length, $hash)
}
$manifest = Join-Path $OutputDir 'SHA256SUMS.txt'
[IO.File]::WriteAllLines($manifest, $lines, (New-Object System.Text.UTF8Encoding($false)))
Write-Host "Manifest: $manifest"
Get-Content -LiteralPath $manifest
