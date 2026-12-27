# The private application never receives the temporary test key.
param([ValidateSet("open", "seal")][string]$Mode)
$ErrorActionPreference = 'Stop'
try {
    $key = [Convert]::FromBase64String($env:CHECK_KEY)
    if ($key.Length -ne 32) { throw }
    $aes = [Security.Cryptography.AesGcm]::new($key, 16)
    if ($Mode -eq 'open') {
        $sealed = [IO.File]::ReadAllBytes((Join-Path $env:RUNNER_TEMP 'input.sealed'))
        if ($sealed.Length -le 28 -or $sealed.Length -gt 32MB) { throw }
        $bytes = [byte[]]::new($sealed.Length - 28)
        $aes.Decrypt([byte[]]($sealed[0..11]), [byte[]]($sealed[12..($sealed.Length - 17)]), [byte[]]($sealed[-16..-1]), $bytes, [byte[]]::new(0))
        $dest = Join-Path $env:RUNNER_TEMP 'checks.zip'
    } else {
        $raw = [IO.File]::ReadAllBytes((Join-Path $env:RUNNER_TEMP 'trial/result.json'))
        if (!$raw.Length -or $raw.Length -gt 4MB) { throw }
        $null = [Text.Encoding]::UTF8.GetString($raw) | ConvertFrom-Json
        $nonce = [Security.Cryptography.RandomNumberGenerator]::GetBytes(12)
        $cipher = [byte[]]::new($raw.Length)
        $tag = [byte[]]::new(16)
        $aes.Encrypt($nonce, $raw, $cipher, $tag, [byte[]]::new(0))
        $bytes = [byte[]]($nonce + $cipher + $tag)
        $dest = Join-Path $env:RUNNER_TEMP "checks-$env:GITHUB_RUN_ID.sealed"
    }
    $out = [IO.File]::Open($dest, [IO.FileMode]::CreateNew)
    try { $out.Write($bytes, 0, $bytes.Length) } finally { $out.Dispose() }
    Write-Host 'PASS · private envelope'
} catch {
    Write-Host 'FAIL · private envelope'
    exit 1
} finally {
    if ($aes) { $aes.Dispose() }
    if ($key) { [Array]::Clear($key, 0, $key.Length) }
}
