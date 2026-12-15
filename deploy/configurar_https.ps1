param([string]$DireccionIP = '127.0.0.1')
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$privateDir = Join-Path $root 'data\https'
$publicDir = Join-Path $root 'static\certs'
$openssl = (Get-Command openssl -ErrorAction SilentlyContinue).Source
if (-not $openssl) { $openssl = 'C:\Program Files\OpenSSL-Win64\bin\openssl.exe' }
if (-not (Test-Path -LiteralPath $openssl)) { throw 'No se encontró OpenSSL.' }
if (-not [System.Net.IPAddress]::TryParse($DireccionIP, [ref]([System.Net.IPAddress]$null))) { throw 'Dirección IP inválida.' }
New-Item -ItemType Directory -Force -Path $privateDir,$publicDir | Out-Null
$requestConfig = Join-Path $privateDir 'request.cnf'
@"
[req]
distinguished_name = dn
[dn]
"@ | Set-Content -LiteralPath $requestConfig -Encoding ascii
function Invoke-OpenSSL {
    & $openssl @args
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo generar o verificar el certificado.' }
}
$caKey = Join-Path $privateDir 'root-ca.key'
$caCert = Join-Path $privateDir 'root-ca.crt'
if (-not (Test-Path -LiteralPath $caKey) -and -not (Test-Path -LiteralPath $caCert)) {
    Invoke-OpenSSL req -config $requestConfig -x509 -newkey rsa:3072 -sha256 -nodes -days 3650 -keyout $caKey -out $caCert -subj '/CN=HP Logistica PWA Local CA/O=HP Logistica' -addext 'basicConstraints=critical,CA:TRUE,pathlen:0' -addext 'keyUsage=critical,keyCertSign,cRLSign'
}
if (-not (Test-Path -LiteralPath $caKey) -or -not (Test-Path -LiteralPath $caCert)) { throw 'Falta la clave o el certificado de la autoridad local. No se reemplaza automáticamente.' }
$serverKey = Join-Path $privateDir 'server.key'
$csr = Join-Path $privateDir 'server.csr'
$serverCert = Join-Path $privateDir 'server.crt'
$extensions = Join-Path $privateDir 'server.ext'
@"
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=IP:$DireccionIP,IP:127.0.0.1,DNS:localhost,DNS:$env:COMPUTERNAME
"@ | Set-Content -LiteralPath $extensions -Encoding ascii
Invoke-OpenSSL req -config $requestConfig -new -newkey rsa:3072 -sha256 -nodes -keyout $serverKey -out $csr -subj '/CN=HP Logistica PWA Local/O=HP Logistica'
Invoke-OpenSSL x509 -req -in $csr -CA $caCert -CAkey $caKey -CAcreateserial -out $serverCert -days 365 -sha256 -extfile $extensions
Invoke-OpenSSL x509 -in $caCert -outform DER -out (Join-Path $publicDir 'hp-pwa-root.cer')
Invoke-OpenSSL verify -CAfile $caCert -verify_ip $DireccionIP $serverCert
Write-Output "HTTPS preparado para https://${DireccionIP}:5443"
Write-Output 'En el teléfono, instala static/certs/hp-pwa-root.cer como certificado de CA.'
