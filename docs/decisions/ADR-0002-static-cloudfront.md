# ADR-0002: Static CloudFront site, not Lambda rendering

- Status: Accepted
- Date: 2026-11-05

## Context

The first release has to match the Atlantis Water Filtration concept page, use HTTPS on `atlantisfiltration.com.au`, stay inexpensive during ideation, and deploy from a Windows laptop. An example architecture used Lambda to render HTML, with DynamoDB when data was required.

The concept page is one HTML document, two images, and a clipboard button. It does not submit a form. Phone, email, and licence number are placeholders in the document.

## Decision

- Serve `frontend/src` from a private S3 bucket through CloudFront.
- Terminate TLS on CloudFront with an ACM certificate in us-east-1. Redirect HTTP to HTTPS. Minimum protocol TLS 1.2. CloudFront refuses a certificate created in any other region.
- Attach a response-headers policy for the content security policy and the other browser headers.
- Reuse the existing Route 53 hosted zone. Add alias records for the apex and `www`. Do not create a hosted zone.
- Create the private bucket with the site stack in ap-southeast-2. Sydney visitors are served from CloudFront edges (`PriceClass_200`). A cache miss reads the Sydney bucket.
- Do not add Lambda, API Gateway, or DynamoDB until something has to be stored or computed. [ADR-0004](ADR-0004-booking-storage.md) is that follow-up: the brochure stays a static file, and `POST /api/bookings` stores a booking.
- Do not add AWS WAF or Shield Advanced in this release. Standard Shield is included with CloudFront. A WAF web ACL has a monthly charge that dominates an idle brochure site, and there is no write API to rate-limit yet.
- Keep Python for the local server, the header values, and the tests.

## Consequences

- An idle site should cost about the hosted zone that already exists, plus negligible S3 and CloudFront traffic.
- A booking form later needs a new decision for where the message is stored. The page itself does not have to move to Lambda. That decision is [ADR-0004](ADR-0004-booking-storage.md).
- The origin is in Sydney. The certificate is in us-east-1, which is an AWS requirement for CloudFront and does not move the files.
- WAF and access logs are a follow-up before a production launch, not a blocker for the concept page.
