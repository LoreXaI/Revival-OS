# This script only signs with ephemeral keys inside the disposable lab.
param([Parameter(Mandatory)][string]$File, [switch]$Lab)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
function Assert-ManagerSignature([string]$Path, [string]$Fingerprint, [bool]$RequireTimestamp) {
    $proof = Get-AuthenticodeSignature -LiteralPath $Path
    if ($proof.Status -ne 'Valid' -or $proof.SignatureType -ne 'Authenticode') { throw "Authenticode rejected: $($proof.Status)" }
    $actual = $proof.SignerCertificate.GetCertHashString('SHA256')
    if ($Fingerprint -notmatch '^[a-fA-F0-9]{64}$' -or $actual -ne $Fingerprint) { throw 'Unexpected publisher certificate' }
    if ($RequireTimestamp -and !$proof.TimeStamperCertificate) { throw 'Missing trusted timestamp' }
    Write-Output "Authenticode validated for $([IO.Path]::GetFileName($Path)), signer SHA256 $actual"
}
$File = (Resolve-Path -LiteralPath $File).Path
if (!$Lab) {
    Assert-ManagerSignature $File $env:SIGNPATH_CERT_SHA256 $true
    exit 0
}
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:HOSTED_ENVIRONMENT -ne 'github-hosted' -or !$env:ImageVersion) { throw 'Disposable hosted Windows runner required' }
$certificate = New-SelfSignedCertificate -Type CodeSigningCert -Subject 'CN=Revival disposable CI test only' -KeyExportPolicy NonExportable -CertStoreLocation Cert:\CurrentUser\My -NotAfter (Get-Date).AddDays(1)
$root = [Security.Cryptography.X509Certificates.X509Store]::new('Root','LocalMachine')
try {
    $root.Open('ReadWrite')
    $root.Add([Security.Cryptography.X509Certificates.X509Certificate2]::new($certificate.RawData))
    $fingerprint = $certificate.GetCertHashString('SHA256')
    $null = Set-AuthenticodeSignature -LiteralPath $File -Certificate $certificate -HashAlgorithm SHA256
    Assert-ManagerSignature $File $fingerprint $false
    $control = Join-Path $env:RUNNER_TEMP 'invalid-signature.exe'
    Copy-Item -LiteralPath $File -Destination $control -Force
    $stream = [IO.File]::Open($control,'Open','ReadWrite')
    try {
        $stream.Position = 2048
        $value = $stream.ReadByte()
        $stream.Position = 2048
        $stream.WriteByte($value -bxor 1)
    } finally { $stream.Dispose() }
    if ((Get-AuthenticodeSignature -LiteralPath $control).Status -eq 'Valid') { throw 'Modified file accepted' }
    Remove-Item -LiteralPath $control
    Write-Output 'Modified control rejected. Test certificate only.'
} finally {
    $root.Remove($certificate)
    $root.Close()
    Remove-Item -LiteralPath "Cert:\CurrentUser\My\$($certificate.Thumbprint)" -DeleteKey
}
