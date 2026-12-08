param([string]$Python, [int]$Port=8861, [switch]$NoBrowser)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
$config=Join-Path $root '.stationmaster.local.json'

if (!$Python) {
    $Python=@((Join-Path $root '.venv/Scripts/python.exe'),(Join-Path ([Environment]::GetFolderPath('Desktop')) 'PyADM1ODE-demo/app/PyADM1ODE/.venv/Scripts/python.exe')) | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if (!$Python) { $Python=(Get-Command python).Source }
}

# One-time key save: the backend reads this file on every start, so the key is
# only typed once. Environment variables still win if the user prefers them.
$saved = $null
if (Test-Path $config) {
    try { $saved = Get-Content -Raw -Encoding UTF8 $config | ConvertFrom-Json } catch { $saved = $null }
}
if (!$saved -or !$saved.api_key) {
    $key = $env:DEEPSEEK_API_KEY
    if (!$key) {
        Write-Host '首次使用：DeepSeek API Key 只保存在本机（.stationmaster.local.json，已 gitignore），以后不再询问。'
        $secure = Read-Host 'DeepSeek API key (hidden)' -AsSecureString
        $key = [Net.NetworkCredential]::new('', $secure).Password
        $secure.Dispose()
    }
    if (!$key) { throw 'DeepSeek API key is empty.' }
    $payload = [ordered]@{
        base_url = 'https://api.deepseek.com'
        model    = 'deepseek-flash'
        api_key  = $key.Trim()
        saved_at = (Get-Date).ToString('yyyy-MM-ddTHH:mm:sszzz')
    }
    $json = ($payload | ConvertTo-Json -Depth 3) + "`n"
    [IO.File]::WriteAllText($config, $json, (New-Object System.Text.UTF8Encoding($false)))
    Write-Host 'API Key 已保存到本机，后续启动自动使用。'
}

if ([Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port -contains $Port) { throw "Port $Port already in use." }
$service=Start-Process -WindowStyle Hidden -FilePath $Python -WorkingDirectory $root -ArgumentList @('webdemo/app.py','--host','127.0.0.1','--port',"$Port") -PassThru
$url="http://127.0.0.1:$Port/static/station/index.html"
$deadline=(Get-Date).AddSeconds(60)
do {
    if ($service.HasExited) { throw "Station startup failed (exit $($service.ExitCode))." }
    try {
        if ((Invoke-WebRequest -UseBasicParsing $url -TimeoutSec 2).StatusCode -eq 200) {
            Write-Host "Station ready: $url"
            if (!$NoBrowser) { Start-Process $url }
            return
        }
    } catch {}
    Start-Sleep -Milliseconds 400
} while ((Get-Date) -lt $deadline)
throw "Station startup timed out. Try $url again after a moment."
