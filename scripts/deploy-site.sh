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
ACCOUNT="$(aws sts get-caller-identity --query Account --output text)"
PACKAGE_BUCKET="atlantis-filtration-site-${ACCOUNT}"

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

if ! aws s3api head-bucket --bucket "$PACKAGE_BUCKET" --region "$SITE_REGION" >/dev/null 2>&1; then
  echo "Site bucket ${PACKAGE_BUCKET} was not found in ${SITE_REGION}. This script packages the booking function into that existing bucket."
  exit 1
fi

NOTIFY="${ATLANTIS_BOOKING_NOTIFY_EMAIL:-}"
NOTIFY_OVERRIDE=()
if [[ -n "$NOTIFY" ]]; then
  NOTIFY_OVERRIDE=("NotifyEmail=${NOTIFY}")
fi
BUILD="$ROOT/build/booking-lambda"
rm -rf "$BUILD"
mkdir -p "$BUILD"
cp "$ROOT/backend/lambda/booking/booking_handler.py" "$BUILD/booking_handler.py"
cp "$ROOT/backend/src/atlantis/bookings.py" "$BUILD/bookings.py"
python3 -m pip install --target "$BUILD" --quiet tzdata
PACKAGED="$ROOT/build/site.packaged.yaml"
aws cloudformation package \
  --region "$SITE_REGION" \
  --template-file "$ROOT/infrastructure/site.yaml" \
  --s3-bucket "$PACKAGE_BUCKET" \
  --s3-prefix lambda \
  --output-template-file "$PACKAGED"

aws cloudformation deploy \
  --region "$SITE_REGION" \
  --stack-name "$STACK" \
  --template-file "$PACKAGED" \
  --parameter-overrides "DomainName=${DOMAIN}" "HostedZoneId=${ZONE_ID}" "Environment=ideation" "CertificateArn=${CERTIFICATE_ARN}" "${NOTIFY_OVERRIDE[@]}" \
  --capabilities CAPABILITY_NAMED_IAM \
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

ADMIN_DOMAIN="$(output AdminHostedUiDomain)"
ADMIN_CLIENT="$(output AdminUserPoolClientId)"
case "$ADMIN_DOMAIN" in
  *[!A-Za-z0-9.-]*) echo "Admin sign-in domain was not a hostname."; exit 1 ;;
esac
case "$ADMIN_CLIENT" in
  *[!A-Za-z0-9]*) echo "Admin client id was not expected."; exit 1 ;;
esac
printf 'window.ATLANTIS_ADMIN = { domain: "%s", clientId: "%s" };\n' "$ADMIN_DOMAIN" "$ADMIN_CLIENT" > "$ROOT/frontend/src/js/admin-config.js"

aws s3 sync "$ROOT/frontend/src" "s3://${BUCKET}" \
  --region "$SITE_REGION" \
  --delete \
  --cache-control "public, max-age=300"

for page in index.html 404.html admin.html; do
  aws s3 cp "$ROOT/frontend/src/${page}" "s3://${BUCKET}/${page}" \
    --region "$SITE_REGION" \
    --cache-control "no-cache" \
    --content-type "text/html; charset=utf-8"
done

aws s3 cp "$ROOT/frontend/src/js/admin-config.js" "s3://${BUCKET}/js/admin-config.js" \
  --region "$SITE_REGION" \
  --cache-control "no-cache" \
  --content-type "text/javascript; charset=utf-8"

ADMIN_POOL="$(output AdminUserPoolId)"
aws cognito-idp set-ui-customization \
  --region "$SITE_REGION" \
  --user-pool-id "$ADMIN_POOL" \
  --client-id "$ADMIN_CLIENT" \
  --css "file://${ROOT}/infrastructure/admin-login.css" \
  --image-file "fileb://${ROOT}/frontend/src/atlantis-mark.png"

aws cloudfront create-invalidation \
  --distribution-id "$DISTRIBUTION" \
  --paths "/*" \
  --output text >/dev/null

echo "Published ${SITE_URL}"
echo "CloudFront hostname: https://$(output DistributionDomainName)"
echo "Booking alerts go to the template addresses unless ATLANTIS_BOOKING_NOTIFY_EMAIL replaces them. Verify each inbox in Amazon SES in ${SITE_REGION}. The first address is the sender. Add further inboxes as a comma-separated list with no spaces."
