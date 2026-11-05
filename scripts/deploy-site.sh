#!/usr/bin/env bash
# Publish the static site. Safe to run from GitHub Actions or Git Bash.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

SITE_REGION="ap-southeast-2"
CERTIFICATE_REGION="us-east-1"
DOMAIN="${ATLANTIS_DOMAIN:-atlantisfiltration.com.au}"
STACK="atlantis-filtration-site"
CERTIFICATE_STACK="atlantis-filtration-certificate"
NAME="${DOMAIN}."

echo "Site bucket region is ${SITE_REGION}."
echo "CloudFront certificate region is ${CERTIFICATE_REGION}. CloudFront only reads custom-domain certificates from that region."

if ! aws sts get-caller-identity --output text >/dev/null; then
  echo "AWS credentials are not available. On a laptop, sign in first. In GitHub Actions, set AWS_DEPLOY_ROLE_ARN."
  exit 1
fi

export NAME
ZONE_ID="$(python3 -c 'import json, os, subprocess
name = os.environ["NAME"]
raw = subprocess.check_output(["aws", "route53", "list-hosted-zones-by-name", "--dns-name", name, "--output", "json"])
zones = [z for z in json.loads(raw).get("HostedZones", []) if z.get("Name") == name and not z.get("Config", {}).get("PrivateZone")]
print(zones[0]["Id"].rsplit("/", 1)[-1] if zones else "")')"
if [[ -z "$ZONE_ID" || "$ZONE_ID" == "None" ]]; then
  echo "No public hosted zone named ${NAME} in this account. This deploy does not create a hosted zone."
  exit 1
fi

TAGS=(Application=atlantis-filtration Environment=ideation Owner=atlantis-filtration CostAllocation=ideation)

aws cloudformation deploy \
  --region "$CERTIFICATE_REGION" \
  --stack-name "$CERTIFICATE_STACK" \
  --template-file "$ROOT/infrastructure/certificate.yaml" \
  --parameter-overrides "DomainName=${DOMAIN}" "HostedZoneId=${ZONE_ID}" "Environment=ideation" \
  --tags "${TAGS[@]}" \
  --no-fail-on-empty-changeset

CERTIFICATE_ARN="$(aws cloudformation describe-stacks \
  --region "$CERTIFICATE_REGION" \
  --stack-name "$CERTIFICATE_STACK" \
  --query "Stacks[0].Outputs[?OutputKey=='CertificateArn'].OutputValue" \
  --output text)"
case "$CERTIFICATE_ARN" in
  arn:aws:acm:us-east-1:*) ;;
  *)
    echo "The certificate stack did not return a us-east-1 certificate ARN."
    exit 1
    ;;
esac

aws cloudformation deploy \
  --region "$SITE_REGION" \
  --stack-name "$STACK" \
  --template-file "$ROOT/infrastructure/site.yaml" \
  --parameter-overrides "DomainName=${DOMAIN}" "HostedZoneId=${ZONE_ID}" "Environment=ideation" "CertificateArn=${CERTIFICATE_ARN}" \
  --tags "${TAGS[@]}" \
  --no-fail-on-empty-changeset

output() {
  aws cloudformation describe-stacks \
    --region "$SITE_REGION" \
    --stack-name "$STACK" \
    --query "Stacks[0].Outputs[?OutputKey=='${1}'].OutputValue" \
    --output text
}

BUCKET="$(output BucketName)"
DISTRIBUTION="$(output DistributionId)"
SITE_URL="$(output SiteUrl)"

case "$BUCKET" in
  atlantis-filtration-site-*) ;;
  *)
    echo "Refusing to upload. Unexpected bucket name."
    exit 1
    ;;
esac

aws s3 sync "$ROOT/frontend/src" "s3://${BUCKET}" \
  --region "$SITE_REGION" \
  --delete \
  --cache-control "public, max-age=300"

for page in index.html 404.html; do
  aws s3 cp "$ROOT/frontend/src/${page}" "s3://${BUCKET}/${page}" \
    --region "$SITE_REGION" \
    --cache-control "no-cache" \
    --content-type "text/html; charset=utf-8"
done

aws cloudfront create-invalidation \
  --distribution-id "$DISTRIBUTION" \
  --paths "/*" \
  --output text >/dev/null

echo "Published ${SITE_URL}"
echo "CloudFront hostname: https://$(output DistributionDomainName)"
echo "DNS can take a few minutes. The page contact lines are still placeholders."
