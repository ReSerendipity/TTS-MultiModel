//! 发布物验签与事务化更新助手（FAM-07 / FAM-08 共用实现）。
//!
//! 信任根固定为 `family-release-2026` 的 SSH Ed25519 公钥；验签由
//! `ssh-keygen -Y verify` 完成，清单原文直接以字节写入 stdin，避免
//! PowerShell 管道编码破坏签名。更新助手在应用退出后备份 `app/`，
//! 等待 NSIS 写入结果并做 HTTP 健康检查，失败时整体回滚。

use anyhow::{anyhow, Context, Result};
use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

pub const RELEASE_SIGNER_ID: &str = "family-release-2026";
pub const RELEASE_ALLOWED_SIGNER: &str =
    "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIMGlF9rRXZkJ8wXwa/cRV/5xYMHZAKx7f1EV0R/OLacl";
pub const SUMS_SIG_NAME: &str = "SHA256SUMS.sig";

fn ssh_keygen() -> PathBuf {
    if let Ok(path) = std::env::var("FAMILY_SSH_KEYGEN") {
        if !path.trim().is_empty() {
            return PathBuf::from(path);
        }
    }
    let system_root = std::env::var("SystemRoot").unwrap_or_else(|_| "C:\\Windows".into());
    let candidate = PathBuf::from(system_root).join("System32\\OpenSSH\\ssh-keygen.exe");
    if candidate.exists() {
        candidate
    } else {
        PathBuf::from("ssh-keygen")
    }
}

/// 校验目录内 `SHA256SUMS.sig` 对 `SHA256SUMS` 的分离签名。
pub fn verify_sums_signature(dir: &Path, sums_name: &str) -> Result<()> {
    let sums = dir.join(sums_name);
    let sig = dir.join(SUMS_SIG_NAME);
    if !sums.is_file() {
        return Err(anyhow!("缺少 {sums_name}，无法验签"));
    }
    if !sig.is_file() {
        return Err(anyhow!("缺少 {SUMS_SIG_NAME}，拒绝未签名更新"));
    }
    let allowed = dir.join("family-allowed-signers");
    fs::write(
        &allowed,
        format!("{RELEASE_SIGNER_ID} {RELEASE_ALLOWED_SIGNER}\n"),
    )
    .context("写入 allowed_signers 失败")?;
    let bytes = fs::read(&sums).context("读取待验签清单失败")?;
    let mut child = Command::new(ssh_keygen())
        .arg("-Y")
        .arg("verify")
        .arg("-f")
        .arg(&allowed)
        .arg("-I")
        .arg(RELEASE_SIGNER_ID)
        .arg("-n")
        .arg("family-release")
        .arg("-s")
        .arg(&sig)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .context("启动 ssh-keygen 失败，无法验签")?;
    child
        .stdin
        .as_mut()
        .ok_or_else(|| anyhow!("无法打开 ssh-keygen stdin"))?
        .write_all(&bytes)
        .context("写入 ssh-keygen stdin 失败")?;
    let output = child.wait_with_output().context("等待 ssh-keygen 失败")?;
    let _ = fs::remove_file(&allowed);
    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(anyhow!("SHA256SUMS 签名校验失败：{}", stderr.trim()));
    }
    Ok(())
}

/// 校验 `.sha256` 清单原始字节的分离签名（SeedVR2 / TTS 的单文件更新线）。
pub fn verify_sha256_signature(raw: &[u8], signature: &[u8]) -> Result<()> {
    let dir = std::env::temp_dir().join(format!(
        "family-sha256-sig-{}-{}",
        std::process::id(),
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_nanos())
            .unwrap_or(0)
    ));
    fs::create_dir_all(&dir).context("创建签名校验目录失败")?;
    let sums = dir.join("SHA256");
    let sig = dir.join(SUMS_SIG_NAME);
    fs::write(&sums, raw).context("写入 .sha256 清单失败")?;
    fs::write(&sig, signature).context("写入 .sha256 签名失败")?;
    let result = verify_sums_signature(&dir, "SHA256");
    let _ = fs::remove_dir_all(&dir);
    result
}

/// 写更新助手并分离启动；调用方随后应立即退出进程。
pub fn launch_update_helper(
    app_dir: &Path,
    setup: &Path,
    exe: &Path,
    version: &str,
    health_url: &str,
    result_file: &Path,
) -> Result<()> {
    let helper = app_dir.join("family_update.ps1");
    fs::write(&helper, UPDATE_HELPER).context("写入 family_update.ps1 失败")?;
    let mut cmd = Command::new("powershell.exe");
    cmd.arg("-NoProfile")
        .arg("-NonInteractive")
        .arg("-ExecutionPolicy")
        .arg("Bypass")
        .arg("-File")
        .arg(&helper)
        .env("FAMILY_INSTALLER", setup)
        .env("FAMILY_APP_DIR", app_dir)
        .env("FAMILY_APP_EXE", exe)
        .env("FAMILY_APP_PID", std::process::id().to_string())
        .env("FAMILY_UPDATE_VERSION", version)
        .env("FAMILY_UPDATE_RESULT", result_file)
        .env("FAMILY_HEALTH_URL", health_url);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const DETACHED_PROCESS: u32 = 0x0000_0008;
        const CREATE_NEW_PROCESS_GROUP: u32 = 0x0000_0200;
        cmd.creation_flags(DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP);
    }
    cmd.spawn().context("启动更新助手失败")?;
    Ok(())
}

const UPDATE_HELPER: &str = r#"$ErrorActionPreference = 'Stop'
$installer = $env:FAMILY_INSTALLER
$appDir = $env:FAMILY_APP_DIR
$appExe = $env:FAMILY_APP_EXE
$pidToWait = [int]$env:FAMILY_APP_PID
$version = $env:FAMILY_UPDATE_VERSION
$resultFile = $env:FAMILY_UPDATE_RESULT
$healthUrl = $env:FAMILY_HEALTH_URL
$stamp = Get-Date -Format 'yyyyMMddHHmmss'
$backup = Join-Path ([IO.Path]::GetDirectoryName($appDir)) ("{0}.family-backup-{1}" -f (Split-Path $appDir -Leaf), $stamp)
$appBackup = Join-Path $backup 'app'

function Write-FamilyLog([string]$message) {
  try {
    $logDir = Split-Path $resultFile -Parent
    New-Item -ItemType Directory -Force -Path $logDir | Out-Null
    Add-Content -LiteralPath (Join-Path $logDir 'family_update.log') -Value ("[{0}] {1}" -f (Get-Date -Format o), $message) -Encoding UTF8
  } catch { }
}

function Test-Health {
  if ([string]::IsNullOrWhiteSpace($healthUrl)) { return $true }
  for ($i = 0; $i -lt 90; $i++) {
    Start-Sleep -Seconds 1
    try {
      $response = Invoke-WebRequest -Uri $healthUrl -UseBasicParsing -TimeoutSec 3
      if ($response.StatusCode -ge 200 -and $response.StatusCode -lt 400) { return $true }
    } catch { }
  }
  return $false
}

try {
  Write-FamilyLog "helper start version=$version app=$appDir"
  try { Wait-Process -Id $pidToWait -Timeout 90 -ErrorAction SilentlyContinue } catch { }
  Start-Sleep -Milliseconds 500
  New-Item -ItemType Directory -Force -Path $backup | Out-Null
  Copy-Item -LiteralPath $appDir -Destination $appBackup -Recurse -Force
  Write-FamilyLog "backup complete $appBackup"
  if (Test-Path -LiteralPath $resultFile) { Remove-Item -LiteralPath $resultFile -Force }
  $installerProcess = Start-Process -FilePath $installer -ArgumentList '/S','/RELAUNCH' -PassThru -Wait
  Write-FamilyLog "installer exit=$($installerProcess.ExitCode)"
  $ok = $false
  if (Test-Path -LiteralPath $resultFile) {
    try {
      $result = Get-Content -LiteralPath $resultFile -Raw | ConvertFrom-Json
      $ok = [bool]$result.success
      Write-FamilyLog "installer result success=$ok message=$($result.message)"
    } catch { Write-FamilyLog "result parse failed: $_" }
  }
  if ($ok) { $ok = Test-Health }
  if (-not $ok) { throw "installer or health check failed" }
  Write-FamilyLog "update success"
  Remove-Item -LiteralPath $backup -Recurse -Force -ErrorAction SilentlyContinue
  exit 0
} catch {
  Write-FamilyLog "update failed: $_"
  try {
    if (Test-Path -LiteralPath $appBackup) {
      if (Test-Path -LiteralPath $appDir) { Remove-Item -LiteralPath $appDir -Recurse -Force }
      Copy-Item -LiteralPath $appBackup -Destination $appDir -Recurse -Force
      Write-FamilyLog "rollback complete"
    }
    if (Test-Path -LiteralPath $appExe) { Start-Process -FilePath $appExe | Out-Null }
  } catch { Write-FamilyLog "rollback failed: $_" }
  exit 1
}
"#;
