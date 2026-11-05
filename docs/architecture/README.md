# Architecture

v0.1.0 is a static site. The browser loads HTML, one small script, two images, and the font stylesheet. Nothing is posted back to AWS.

## Local runtime

`scripts/run-local.ps1` serves `frontend/src` on `127.0.0.1`. The Python process adds the same security headers CloudFront sends in production. It does not create AWS resources.

## Hosted runtime

```text
Route 53 (existing zone)
    alias A and AAAA
        CloudFront  HTTPS, TLS 1.2, security headers
            private S3 bucket  (no public website endpoint)
```

- The bucket blocks public access. CloudFront reads it with origin access control.
- The bucket is in ap-southeast-2. The certificate is in us-east-1 because CloudFront only accepts custom-domain certificates from that region. CloudFront itself is global and Sydney is in the price class.
- Visitors in Sydney are served from CloudFront edge locations. `PriceClass_200` includes Australia.
- `www` and the apex name share one distribution.
- Missing objects return the branded 404 page. S3 often answers 403 for a missing key when listing is denied, so both 403 and 404 are mapped to that page.
- There is no Lambda, API Gateway, DynamoDB, or WAF in this release. See [ADR-0002](../decisions/ADR-0002-static-cloudfront.md).

## Repository map

```text
atlantis-filtration/
  frontend/src/                 Public pages and images
  backend/src/atlantis/         Local server and header values
  backend/tests/
  infrastructure/site.yaml          ap-southeast-2 bucket, CloudFront, DNS
  infrastructure/certificate.yaml   us-east-1 CloudFront certificate
  infrastructure/github-deploy-policy.json
  scripts/run-local.ps1
  scripts/deploy-aws.ps1
  scripts/bootstrap-github-oidc.ps1
  .github/workflows/deploy-site.yml
```

## Boundaries

- Browser-facing markup and styles belong in `frontend/src/`.
- Header values used by the local server belong in `backend/src/atlantis/security_headers.py` and must match `infrastructure/site.yaml`.
- A future booking API would be a new path behind CloudFront. It should not replace this static page with a Lambda-rendered document.
