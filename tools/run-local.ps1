param(
    [ValidateSet("1.5B", "3B")] [string]$Size = "1.5B",
    [string]$RunId
)

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath (Join-Path $PSScriptRoot "..")
$tooling = ".tooling"
New-Item -ItemType Directory -Force "$tooling/models" | Out-Null

function Get-VerifiedAsset($Url, $Path, $ExpectedSha256) {
    if (!(Test-Path -LiteralPath $Path)) {
        curl.exe --location --fail --silent --show-error --retry 2 --output "$Path.part" $Url
        if ($LASTEXITCODE -ne 0) { throw "Download failed for $Url" }
        if ((Get-FileHash -LiteralPath "$Path.part" -Algorithm SHA256).Hash.ToLower() -ne $ExpectedSha256) {
            throw "Checksum mismatch for $Path"
        }
        Move-Item -LiteralPath "$Path.part" -Destination $Path
    }
    if ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLower() -ne $ExpectedSha256) {
        throw "Checksum mismatch for $Path"
    }
}

$zip = "$tooling/llama-b12927-bin-win-vulkan-x64.zip"
$archive = "$tooling/llama-b12927"
$binary = "$archive/llama-server.exe"
$config = "configs/local_multiframework.yaml"
if ($Size -eq "3B") { $config = "configs/local_multiframework_3b.yaml" }
if (!$RunId) { $RunId = if ($Size -eq "3B") { "local-multiframework-3b" } else { "local-multiframework" } }
$configModel = & ./.venv/Scripts/python -X utf8 -c "import json,sys; from qbext.config import load_config; print(json.dumps(load_config(sys.argv[1])['generation']['models'][0]))" $config
if ($LASTEXITCODE -ne 0) { throw "Unable to read $config." }
$configModel = $configModel | ConvertFrom-Json
$aliasName = $configModel.id
$modelName = "qwen2.5-coder-$($Size.ToLower())-instruct-q4_k_m.gguf"
$model = "$tooling/models/$modelName"
$snapshot = $configModel.snapshot

Get-VerifiedAsset "https://github.com/ggml-org/llama.cpp/releases/download/b12927/llama-b12927-bin-win-vulkan-x64.zip" `
    $zip $snapshot.windows_vulkan_zip_sha256
Get-VerifiedAsset "$($snapshot.repository)/resolve/$($snapshot.revision)/$modelName" $model $snapshot.sha256
if (!(Test-Path -LiteralPath $binary)) {
    Expand-Archive -LiteralPath $zip -DestinationPath $archive
}

$localKey = [Guid]::NewGuid().ToString("N") + [Guid]::NewGuid().ToString("N")
$previousServerKey = $env:LLAMA_API_KEY
$previousClientKey = $env:QBEXT_LOCAL_API_KEY
$env:LLAMA_API_KEY = $localKey
$env:QBEXT_LOCAL_API_KEY = $localKey
$server = $null
try {
    $argsList = "-m $model --host 127.0.0.1 --port 8087 --alias $aliasName -c 8192 -np 4 -t 8 -ngl 99 --device Vulkan0 --cors-origins localhost --no-ui"
    $server = Start-Process -FilePath (Resolve-Path -LiteralPath $binary) -ArgumentList $argsList -WindowStyle Hidden `
        -RedirectStandardOutput "$tooling/llama-stdout.log" -RedirectStandardError "$tooling/llama-stderr.log" -PassThru
    $server.Id | Set-Content -Encoding ASCII "$tooling/llama-pid.txt"
    $deadline = [DateTime]::UtcNow.AddSeconds(90)
    $ready = $false
    while (!$server.HasExited -and [DateTime]::UtcNow -lt $deadline) {
        $response = curl.exe --noproxy "*" --silent --max-time 2 "http://127.0.0.1:8087/health"
        if ($LASTEXITCODE -eq 0 -and $response -match '"status"\s*:\s*"ok"') {
            $ready = $true
            break
        }
        Start-Sleep -Seconds 1
    }
    if (!$ready) {
        Get-Content "$tooling/llama-stderr.log" -Tail 25
        throw "The local inference server did not become ready."
    }
    & ./.venv/Scripts/python -X utf8 -m qbext.cli generate --config $config --run-id $RunId
    if ($LASTEXITCODE -ne 0) { throw "Generation exited with code $LASTEXITCODE." }
    & ./.venv/Scripts/python -X utf8 -m qbext.cli evaluate --mode multiframework --run-id $RunId
    if ($LASTEXITCODE -ne 0) { throw "Evaluation exited with code $LASTEXITCODE." }
}
finally {
    if ($server -and !$server.HasExited) { Stop-Process -Id $server.Id }
    $env:LLAMA_API_KEY = $previousServerKey
    $env:QBEXT_LOCAL_API_KEY = $previousClientKey
}
