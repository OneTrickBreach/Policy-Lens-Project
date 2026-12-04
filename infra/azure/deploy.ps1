<#
.SYNOPSIS
A11.2: deploy the review service on Azure Container Apps, under the Azure subscription you are
signed in to (D-018, D-062, docs/specs/deploy.md).

.DESCRIPTION
Run it from a clean checkout of main, at the repository's root, with Docker Desktop running and
`az login` done:

    powershell -ExecutionPolicy Bypass -File infra\azure\deploy.ps1 `
        -ResourceGroup policylens-rg -Location northcentralus -AppName policylens

It is safe to run again: what exists is kept, and the app gets the new image.

1. Bundles the run (policylens.api.deploy): the allowlist the image is built from, and nothing
   else from the working tree.
2. Builds the image here with Docker and pushes it to a Basic container registry. ACR Tasks
   (`az acr build`) don't run on Azure for Students subscriptions.
3. Creates an Azure Files share for the review log (D-061), and the container app: external
   HTTPS on port 8000, max replicas 1, scale to zero (unless -MinReplicas 1).
4. Mounts the share at /mnt/overrides, then checks /health and that the log is on the share.

The service serves the logged run without --live: no local models, no API key, no .env.
Teardown: az group delete --name <ResourceGroup> --yes
#>
[CmdletBinding()]
param(
    [string]$ResourceGroup = "policylens-rg",
    [string]$Location = "northcentralus",  # Track C's subscription; Azure for Students allows a few regions each
    [string]$AppName = "policylens",
    [string]$Run = "evals/results/2026-11-25-stage2-ablation-validation-silver-advisory",
    [ValidateRange(0, 1)][int]$MinReplicas = 0
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version 2.0
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

function Invoke-Az {
    # az, stopping the script if it fails. Only its first two words are repeated in the error,
    # never its arguments, since one may be a password or a key.
    $out = & az @args
    if ($LASTEXITCODE -ne 0) { throw "az $($args[0]) $($args[1]) failed (exit $LASTEXITCODE): see above" }
    return $out
}

function Assert-Exit([string]$What) {
    if ($LASTEXITCODE -ne 0) { throw "$What failed (exit $LASTEXITCODE): see above" }
}

function Write-Step([string]$Text) {
    Write-Host ""
    Write-Host "== $Text" -ForegroundColor Cyan
}

$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $Root
$Utf8 = New-Object System.Text.UTF8Encoding $false

Write-Step "0/8 Checking the tools and the account"
foreach ($tool in "az", "docker", "uv", "git") {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        throw "$tool isn't on PATH (docs/specs/deploy.md, 'Before you start')"
    }
}
docker info --format "{{.ServerVersion}}" | Out-Null
Assert-Exit "docker info (is Docker Desktop running?)"
Invoke-Az extension add --name containerapp --upgrade --yes --only-show-errors -o none
$SubscriptionName = Invoke-Az account show --query name -o tsv
$SubscriptionId = Invoke-Az account show --query id -o tsv
Write-Host "Subscription: $SubscriptionName ($SubscriptionId). Press Ctrl+C now if it isn't the one to bill."

# Registry and storage names are global, so they carry a suffix from the subscription and group:
# the same on every run of this script, and different for each subscription.
$Sha = [System.Security.Cryptography.SHA256]::Create()
$Hash = $Sha.ComputeHash([System.Text.Encoding]::UTF8.GetBytes("$SubscriptionId/$ResourceGroup"))
$Suffix = (-join ($Hash | ForEach-Object { $_.ToString("x2") })).Substring(0, 8)
$Registry = "policylens$Suffix"
$Storage = "policylens$Suffix"
$Environment = "$AppName-env"
$Share = "overrides"        # the Azure Files share
$StorageName = "overrides"  # its name in the Container Apps environment
$Deploy = Join-Path $Root ".cache\deploy"
$Bundle = Join-Path $Deploy "bundle"

Write-Step "1/8 Bundling $Run"
uv run python -m policylens.api.deploy bundle --run $Run --out $Bundle
Assert-Exit "the bundle"
$Manifest = Get-Content (Join-Path $Bundle "BUNDLE.json") -Raw | ConvertFrom-Json
$Commit = $Manifest.commit
$Tag = $Commit.Substring(0, 12)
$RunName = Split-Path $Manifest.run -Leaf

Write-Step "2/8 Registering the resource providers (a minute or two, the first time)"
foreach ($ns in "Microsoft.App", "Microsoft.ContainerRegistry", "Microsoft.Storage", "Microsoft.OperationalInsights") {
    Invoke-Az provider register --namespace $ns --wait -o none
}

Write-Step "3/8 Resource group $ResourceGroup in $Location"
try {
    Invoke-Az group create --name $ResourceGroup --location $Location --tags project=policylens -o none
} catch {
    throw "$_ If it says RequestDisallowedByAzure, this subscription can't deploy to $Location. Rerun with -Location set to a region it allows (docs/specs/deploy.md)."
}

Write-Step "4/8 Container registry $Registry, and the image built here"
if (-not (Invoke-Az acr list --resource-group $ResourceGroup --query "[?name=='$Registry'].name" -o tsv)) {
    Invoke-Az acr create --name $Registry --resource-group $ResourceGroup --location $Location --sku Basic --admin-enabled true -o none
}
$Server = Invoke-Az acr show --name $Registry --query loginServer -o tsv
$Image = "$Server/policylens:$Tag"
docker build --platform linux/amd64 --build-arg "RUN=$RunName" `
    --label "org.opencontainers.image.revision=$Commit" `
    -f (Join-Path $Bundle "infra\Dockerfile") -t $Image $Bundle
Assert-Exit "docker build"
Invoke-Az acr login --name $Registry --only-show-errors
docker push $Image
Assert-Exit "docker push"

Write-Step "5/8 The review log's file share"
if (-not (Invoke-Az storage account list --resource-group $ResourceGroup --query "[?name=='$Storage'].name" -o tsv)) {
    Invoke-Az storage account create --name $Storage --resource-group $ResourceGroup --location $Location `
        --sku Standard_LRS --kind StorageV2 --min-tls-version TLS1_2 --allow-blob-public-access false `
        --https-only true -o none
}
$Exists = Invoke-Az storage share-rm exists --resource-group $ResourceGroup --storage-account $Storage --name $Share --query exists -o tsv
if ($Exists -ne "true") {
    Invoke-Az storage share-rm create --resource-group $ResourceGroup --storage-account $Storage --name $Share --quota 1 -o none
}
$Key = Invoke-Az storage account keys list --resource-group $ResourceGroup --account-name $Storage --query "[0].value" -o tsv

Write-Step "6/8 Container Apps environment $Environment (workload profiles, so it can mount the share)"
# New environments can default to Express mode, which can't mount Azure Files (Microsoft's
# Container Apps express overview). The CLI's `env create` can't ask for another mode, and its
# `env show` doesn't return the mode, since environmentMode is new in this API version. So the
# environment is made and checked through the REST API, as Track C did on Nov 23 (#75).
$EnvApi = "2026-03-02-preview"
$EnvUrl = "https://management.azure.com/subscriptions/$SubscriptionId/resourceGroups/$ResourceGroup/providers/Microsoft.App/managedEnvironments/${Environment}?api-version=$EnvApi"
if (-not (Invoke-Az containerapp env list --resource-group $ResourceGroup --query "[?name=='$Environment'].name" -o tsv)) {
    $Body = @{
        location   = $Location
        tags       = @{ project = "policylens" }
        properties = @{  # no Log Analytics: appLogsConfiguration is left out
            environmentMode  = "WorkloadProfiles"
            workloadProfiles = @(@{ name = "Consumption"; workloadProfileType = "Consumption" })
        }
    }
    $BodyFile = Join-Path $Deploy "env.json"  # a file, since PowerShell 5.1 mangles quotes passed to az
    [System.IO.File]::WriteAllText($BodyFile, ($Body | ConvertTo-Json -Depth 5), $Utf8)
    Invoke-Az rest --method put --url $EnvUrl --body "@$BodyFile" --headers "Content-Type=application/json" -o none
    Remove-Item $BodyFile
}
$State = $null
for ($i = 0; $i -lt 60 -and $State -ne "Succeeded"; $i++) {  # the PUT returns before it's made
    $State = Invoke-Az rest --method get --url $EnvUrl --query properties.provisioningState -o tsv
    if ($State -eq "Failed") { throw "$Environment failed to provision: see it in the portal" }
    if ($State -ne "Succeeded") { Start-Sleep -Seconds 10 }
}
if ($State -ne "Succeeded") { throw "$Environment is still $State after 10 minutes: rerun the script once it's done" }
$Mode = Invoke-Az rest --method get --url $EnvUrl --query properties.environmentMode -o tsv
if ($Mode -ne "WorkloadProfiles") {
    throw "$Environment is a '$Mode' environment, not WorkloadProfiles. An Express one can't mount an Azure Files share. Delete the app and the environment (az containerapp delete, then az containerapp env delete), and rerun: the script makes a workload-profiles one (docs/specs/deploy.md, step 6)."
}
Invoke-Az containerapp env storage set --name $Environment --resource-group $ResourceGroup --storage-name $StorageName `
    --azure-file-account-name $Storage "--azure-file-account-key=$Key" --azure-file-share-name $Share `
    --access-mode ReadWrite -o none

Write-Step "7/8 Container app ${AppName}: image $Tag, max replicas 1, min replicas $MinReplicas"
if (-not (Invoke-Az containerapp list --resource-group $ResourceGroup --query "[?name=='$AppName'].name" -o tsv)) {
    $User = Invoke-Az acr credential show --name $Registry --query username -o tsv
    $Password = Invoke-Az acr credential show --name $Registry --query "passwords[0].value" -o tsv
    Invoke-Az containerapp create --name $AppName --resource-group $ResourceGroup --environment $Environment `
        --image $Image --registry-server $Server --registry-username $User "--registry-password=$Password" `
        --ingress external --target-port 8000 --min-replicas $MinReplicas --max-replicas 1 `
        --cpu 0.25 --memory 0.5Gi -o none
    $Password = $null
} else {
    Invoke-Az containerapp update --name $AppName --resource-group $ResourceGroup --image $Image `
        --min-replicas $MinReplicas --max-replicas 1 -o none
}
# The share is mounted through the app's YAML, as Microsoft's tutorial does: `show`, add the volume
# (policylens.api.deploy mount, which also leaves the secrets list out so they're kept), `update`.
$ShowFile = Join-Path $Deploy "app.show.json"
$SpecFile = Join-Path $Deploy "app.yaml"
$Show = Invoke-Az containerapp show --name $AppName --resource-group $ResourceGroup -o json
[System.IO.File]::WriteAllText($ShowFile, ($Show -join "`n"), $Utf8)
uv run python -m policylens.api.deploy mount --app $ShowFile --storage $StorageName --out $SpecFile
Assert-Exit "the mount"
try {
    Invoke-Az containerapp update --name $AppName --resource-group $ResourceGroup --yaml $SpecFile -o none
} catch {
    throw "$_ If it says the volume or its storage type isn't supported, $Environment is probably an Express-mode environment, which can't mount Azure Files (docs/specs/deploy.md, step 6)."
}
Remove-Item $ShowFile, $SpecFile

Write-Step "8/8 Checking the URL"
$Fqdn = Invoke-Az containerapp show --name $AppName --resource-group $ResourceGroup --query properties.configuration.ingress.fqdn -o tsv
$Url = "https://$Fqdn"
$Health = $null
for ($i = 0; $i -lt 12 -and -not $Health; $i++) {  # a replica starts on the first request
    try { $Health = Invoke-RestMethod -Uri "$Url/health" -TimeoutSec 30 } catch { Start-Sleep -Seconds 10 }
}
if (-not $Health) {
    throw "No answer from $Url/health. Its logs: az containerapp logs show --name $AppName --resource-group $ResourceGroup --type console"
}
if ($Health.run -ne $Manifest.name -or $Health.live) {
    throw "$Url serves $($Health.run) (live decisions: $($Health.live)), not $($Manifest.name) with live decisions off"
}
$Logged = Invoke-Az storage file list --share-name $Share --account-name $Storage "--account-key=$Key" --query "[].name" -o tsv
if (@($Logged) -notcontains "$RunName.jsonl") {
    Write-Warning "The review log isn't on the share yet. Open $Url once more, then check the share in the portal (docs/specs/deploy.md, 'Checks')."
}
Write-Host ""
Write-Host "Live: $Url" -ForegroundColor Green
Write-Host "Serving $($Health.run): $($Health.cases) cases, stage 2 $($Health.stage2_mode), commit $Tag. Review log: the share $Share in $Storage."
Write-Host "Costs: the registry about `$5 a month, the share a few cents; the app scales to zero."
Write-Host "Teardown, after the course: az group delete --name $ResourceGroup --yes"
