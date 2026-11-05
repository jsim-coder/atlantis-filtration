# Delivery

## Local concept page

Acceptance criteria:

- The home page shows the Atlantis mark, the wordmark, and the heading "Cleaner water from every tap in your home."
- Services, water testing, how it works, questions, and the contact card are on the page.
- Phone, email, and licence number are still the concept placeholders.
- Copy selects or copies the contact line and does not inject markup.
- A missing path returns the not-found page.
- Responses include the security headers in `atlantis.security_headers`.

### Manual test path

1. From the repository root, run `powershell -File scripts/run-local.ps1`.
2. Open the printed URL.
3. Confirm the heading, the six services, the test table, and the contact placeholders.
4. Choose **Copy** beside the phone line. The button should read **Copied** or **Selected**.
5. Open `/missing`. Expect "Page not found".
6. Narrow the browser to a phone width and confirm the navigation keeps **Book a test** and the sections stack.

Rollback: stop the local process. No infrastructure is created.

## HTTPS site

Acceptance criteria:

- `scripts/deploy-aws.ps1` deploys the certificate in us-east-1, deploys `infrastructure/site.yaml` in ap-southeast-2, and uploads `frontend/src`.
- `https://atlantisfiltration.com.au` and `https://www.atlantisfiltration.com.au` serve the page.
- The S3 website endpoint is not public.
- The browser shows a valid certificate and redirects HTTP to HTTPS.

### Manual test path

1. Confirm `aws sts get-caller-identity` in the account that owns the hosted zone.
2. Run `powershell -File scripts/deploy-aws.ps1`.
3. Open the printed CloudFront hostname, then the apex URL after DNS settles.
4. Confirm the same heading and placeholders as the local page.
5. Open `http://atlantisfiltration.com.au` and confirm it redirects to HTTPS.

Rollback: upload the previous `frontend/src` and invalidate CloudFront. To remove the hosting stack, empty the bucket if you clear the retain setting, delete stack `atlantis-filtration-site`, and leave the domain registration and hosted zone in place. The alias records are part of the stack.

## Residual risk

- Contact details are placeholders, so the live page cannot take a real booking until those values are supplied.
- There is no WAF, no access log, and no uptime alarm.
- The GitHub role can change records in the existing hosted zone. That is required to point the domain at CloudFront.
- The laptop deploy uses the AWS identity already configured on that machine. That identity is not stored in the repository.
