# FAM-07：为 TTSMultiModel 单文件安装包生成 .sha256 并做 SSH Ed25519 分离签名。
# 用法：
#   $env:FAMILY_RELEASE_KEY = "C:\keys\family-release-ssh"
#   .\scripts\release\sign_release.ps1 -ExePath .\dist\TTSMultiModel-Setup-v2.12.6.exe
param(
  [Parameter(Mandatory = $true)][string]$ExePath
)
$ErrorActionPreference = 'Stop'
$key = $env:FAMILY_RELEASE_KEY
if (-not $key -or -not (Test-Path $key)) { throw 'FAMILY_RELEASE_KEY 未指向发布私钥' }
if (-not (Test-Path -LiteralPath $ExePath)) { throw "发布文件不存在: $ExePath" }
$hash = (Get-FileHash -LiteralPath $ExePath -Algorithm SHA256).Hash.ToLowerInvariant()
$sumPath = "$ExePath.sha256"
[IO.File]::WriteAllText($sumPath, $hash, (New-Object Text.UTF8Encoding($false)))
& ssh-keygen -Y sign -f $key -n family-release $sumPath | Out-Null
if (-not (Test-Path "$sumPath.sig")) { throw 'ssh-keygen 未生成 .sha256.sig' }
Write-Output "已签名: $sumPath.sig"
