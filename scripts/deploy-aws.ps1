$ErrorActionPreference = "Stop"
if (Get-Variable -Name PSNativeCommandUseErrorActionPreference -ErrorAction SilentlyContinue) {
    $PSNativeCommandUseErrorActionPreference = $false
}
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$siteRegion = "ap-southeast-2"
$certificateRegion = "us-east-1"
$domain = if ($env:ATLANTIS_DOMAIN) { $env:ATLANTIS_DOMAIN } else { "atlantisfiltration.com.au" }
$stack = "atlantis-filtration-site"
$certificateStack = "atlantis-filtration-certificate"
$zoneName = "$domain."

Write-Host "Site bucket region is $siteRegion."
Write-Host "CloudFront certificate region is $certificateRegion. CloudFront only reads custom-domain certificates from that region."

aws sts get-caller-identity --output text | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "AWS credentials are not available. Sign in with the AWS CLI, then run this script again."
}

$zonesJson = aws route53 list-hosted-zones-by-name --dns-name $zoneName --output json
if ($LASTEXITCODE -ne 0) {
    throw "Route 53 lookup failed for $zoneName"
}
$zones = ($zonesJson | ConvertFrom-Json).HostedZones
$zone = $zones | Where-Object { $_.Name -eq $zoneName -and -not $_.Config.PrivateZone } | Select-Object -First 1
if (-not $zone) {
    throw "No public hosted zone named $zoneName in this account. This script does not create a hosted zone."
}
$zoneId = $zone.Id -replace "^/hostedzone/", ""

$tags = @(
    "Application=atlantis-filtration",
    "Environment=ideation",
    "Owner=atlantis-filtration",
    "CostAllocation=ideation"
)
aws cloudformation deploy `
    --region $certificateRegion `
    --stack-name $certificateStack `
    --template-file (Join-Path $root "infrastructure\certificate.yaml") `
    --parameter-overrides "DomainName=$domain" "HostedZoneId=$zoneId" "Environment=ideation" `
    --tags $tags `
    --no-fail-on-empty-changeset
if ($LASTEXITCODE -ne 0) {
    throw "Certificate deploy failed. The Sydney site stack was not changed."
}

$certificateArn = (aws cloudformation describe-stacks `
    --region $certificateRegion `
    --stack-name $certificateStack `
    --query "Stacks[0].Outputs[?OutputKey=='CertificateArn'].OutputValue" `
    --output text).Trim()
if ($LASTEXITCODE -ne 0 -or $certificateArn -notlike "arn:aws:acm:us-east-1:*") {
    throw "The certificate stack did not return a us-east-1 certificate ARN."
}

aws cloudformation deploy `
    --region $siteRegion `
    --stack-name $stack `
    --template-file (Join-Path $root "infrastructure\site.yaml") `
    --parameter-overrides "DomainName=$domain" "HostedZoneId=$zoneId" "Environment=ideation" "CertificateArn=$certificateArn" `
    --tags $tags `
    --no-fail-on-empty-changeset
if ($LASTEXITCODE -ne 0) {
    throw "CloudFormation deploy failed. No files were uploaded."
}

function Get-StackOutput([string]$Key) {
    $value = aws cloudformation describe-stacks `
        --region $siteRegion `
        --stack-name $stack `
        --query "Stacks[0].Outputs[?OutputKey=='$Key'].OutputValue" `
        --output text
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($value) -or $value -eq "None") {
        throw "Stack $stack has no output $Key"
    }
    return $value.Trim()
}

$bucket = Get-StackOutput "BucketName"
$distributionId = Get-StackOutput "DistributionId"
$siteUrl = Get-StackOutput "SiteUrl"
$cloudFrontHost = Get-StackOutput "DistributionDomainName"

if ($bucket -notlike "atlantis-filtration-site-*") {
    throw "Refusing to upload. Unexpected bucket name."
}

$source = Join-Path $root "frontend\src"
aws s3 sync $source "s3://$bucket" --region $siteRegion --delete --cache-control "public, max-age=300"
if ($LASTEXITCODE -ne 0) {
    throw "Upload to the private bucket failed."
}
foreach ($page in @("index.html", "404.html")) {
    aws s3 cp (Join-Path $source $page) "s3://$bucket/$page" `
        --region $siteRegion `
        --cache-control "no-cache" `
        --content-type "text/html; charset=utf-8"
    if ($LASTEXITCODE -ne 0) {
        throw "Upload of $page failed."
    }
}

aws cloudfront create-invalidation --distribution-id $distributionId --paths "/*" --output text | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "CloudFront invalidation failed. The new files are in the bucket and will appear when the previous cache expires."
}

Write-Host "Published $siteUrl"
Write-Host "CloudFront hostname: https://$cloudFrontHost"
Write-Host "DNS can take a few minutes. The page contact lines are still placeholders."
