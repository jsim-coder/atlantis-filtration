# ADR-0004: Save bookings in DynamoDB and alert by email

- Status: Accepted
- Date: 2026-11-10

## Context

The concept page now asks a visitor for a phone number and an email address so the business can arrange an onsite water test. Suburb is optional. The page itself is still a static file. Something has to validate the message, store it, and tell the business it arrived.

The alert email is the notice that a booking arrived. The database is the record. The admin list of that record is [ADR-0005](ADR-0005-admin-bookings.md).

## Decision

- Keep serving the brochure from S3 and CloudFront. Add `POST /api/bookings` on the same hostname. Use an HTTP API in ap-southeast-2 because it is the cheaper regional proxy and it can throttle the whole route. A REST API usage plan would need an API key, and a public page cannot keep a key secret. AWS WAF stays off because its monthly charge is still the expensive part.
- Run one Python 3.12 Lambda, on arm64, to validate the body and write the item. The Lambda does not render the brochure. Return 400, 201, or 500. Do not return 403, because CloudFront turns distribution-wide 403 and 404 responses into the HTML 404 page.
- Store items in `atlantis-filtration-bookings`. On-demand capacity, encryption on, point-in-time recovery off, and the table retained if the stack is deleted. The partition key is `BOOKING`. The sort key is the UTC time plus an id. The Lambda role may `PutItem` a new booking, `Query` the booking list, and `GetItem` plus `UpdateItem` for an admin note or status change. It may not scan the table.
- Email booking alerts with Amazon SES in ap-southeast-2. The default recipients are `James.Renouf@gmail.com` and `service@waterrelief247.com.au`. The first address is the sender so a sandbox account can deliver the alert. Further inboxes are added as a comma-separated `NotifyEmail` value with no spaces, or through `ATLANTIS_BOOKING_NOTIFY_EMAIL` at deploy time, with the first address remaining the sender. The sender identity is already verified in this account, so the template creates an SES identity for the second address only. Each address has to be verified in SES while the account is still in the sandbox. If the list is blank, or SES rejects a send, the booking is still saved and the visitor still sees success. The visitor is not emailed.
- Do not email the visitor. Do not store an IP address. Do not log the phone number or email address. A honeypot field and an 8 KB body limit sit in front of the write. The API stage allows about 2 requests per second, with a burst of 5.
- Package the function into the existing private site bucket under `lambda/`, then deny CloudFront reads of that prefix. The file sync removes the zip after Lambda has copied it.

## Consequences

- Bookings are saved on the live site before an admin address exists. Alerts start after that address is set and the SES verification link is opened.
- The GitHub deploy role in git can create this function, table, and API. The role already in the account does not have those permissions until `scripts/bootstrap-github-oidc.ps1` is run again. The laptop deploy uses the identity already signed in on that machine.
- On-demand DynamoDB is not the provisioned always-free tier. An idle table has no read or write charge. Lambda is billed per request after the free tier.
- The business reads the alert email. The DynamoDB console is not the admin interface.
- The admin list is [ADR-0005](ADR-0005-admin-bookings.md).
