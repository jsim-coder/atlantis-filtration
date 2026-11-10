# Architecture

v0.2.0 is a static brochure plus one booking endpoint. The browser loads HTML, one small script, two images, and the font stylesheet. A booking is the only request posted back to AWS.

## Local runtime

`scripts/run-local.ps1` serves `frontend/src` on `127.0.0.1`. The Python process adds the same security headers CloudFront sends in production. `POST /api/bookings` uses the same validation as the Lambda and appends the booking to `.local/bookings.jsonl` (or `ATLANTIS_BOOKING_FILE`). `GET /api/bookings` reads that file so `admin.html` can show it on this computer without Cognito. It does not create AWS resources and it does not send email.

## Hosted runtime

```text
Route 53 (existing zone)
    alias A and AAAA
        CloudFront  HTTPS, TLS 1.2, security headers
            private S3 bucket          HTML, CSS, images, scripts
            HTTP API  /api/*           Python Lambda in ap-southeast-2
                                           POST  DynamoDB PutItem, then SES
                                           GET   DynamoDB Query, Cognito JWT, admin group only
                                           POST /api/bookings/update   note and complete flag, same JWT
```

- The bucket blocks public access. CloudFront reads site files with origin access control. Objects under `lambda/` are denied to CloudFront; that prefix holds the function package during deploy.
- The bucket, the booking function, the HTTP API, the table, and SES are in ap-southeast-2. The certificate is in us-east-1 because CloudFront only accepts custom-domain certificates from that region. CloudFront itself is global and Sydney is in the price class.
- Visitors in Sydney are served from CloudFront edge locations. `PriceClass_200` includes Australia.
- `www` and the apex name share one distribution.
- Missing site objects return the branded 404 page. S3 often answers 403 for a missing key when listing is denied, so both 403 and 404 are mapped to that page. The booking function returns 400, 201, or 500 so that mapping does not replace an API error with the 404 page.
- The brochure is not rendered by Lambda. See [ADR-0002](../decisions/ADR-0002-static-cloudfront.md), [ADR-0004](../decisions/ADR-0004-booking-storage.md), and [ADR-0005](../decisions/ADR-0005-admin-bookings.md).

## Repository map

```text
atlantis-filtration/
  frontend/src/                 Public pages, images, and page scripts
  backend/src/atlantis/         Local server, booking validation, header values
  backend/lambda/booking/       Lambda entry point, packaged at deploy time
  backend/tests/
  infrastructure/site.yaml          ap-southeast-2 bucket, CloudFront, DNS, booking API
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
- Booking validation belongs in `backend/src/atlantis/bookings.py`. The Lambda copies that file into the deployment zip. It does not render the brochure.
