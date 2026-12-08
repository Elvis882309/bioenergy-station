# 一次性保存 DeepSeek API Key（只写入本机，不进仓库）
# 用法：右键「使用 PowerShell 运行」，或：
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools/set-deepseek-key.ps1
param(
  [string]$Model = 'deepseek-flash',
  [string]$BaseUrl = 'https://api.deepseek.com'
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$config = Join-Path $root '.stationmaster.local.json'

Write-Host 'DeepSeek API Key 只保存在本机：'
Write-Host "  $config"
Write-Host '（该文件已加入 .gitignore，不会提交到仓库；网页也拿不到明文密钥。）'
Write-Host ''
$secure = Read-Host '粘贴 DeepSeek API Key（输入不显示）' -AsSecureString
$key = [Net.NetworkCredential]::new('', $secure).Password
$secure.Dispose()
if (!$key) { throw 'API Key 为空，未保存。' }
$key = $key.Trim()
if (!$key.StartsWith('sk-')) { Write-Host '提示：DeepSeek 的 Key 通常以 sk- 开头，请确认粘贴正确。' }

$payload = [ordered]@{
  base_url = $BaseUrl
  model    = $Model
  api_key  = $key
  saved_at = (Get-Date).ToString('yyyy-MM-ddTHH:mm:sszzz')
}
$json = ($payload | ConvertTo-Json -Depth 3) + "`n"
[IO.File]::WriteAllText($config, $json, (New-Object System.Text.UTF8Encoding($false)))
Write-Host ''
Write-Host ("已保存：模型 " + $Model + "，密钥 " + $key.Substring(0, 3) + '…' + $key.Substring($key.Length - 4))
Write-Host '以后启动实时后端会自动读取，无需再次输入。'
