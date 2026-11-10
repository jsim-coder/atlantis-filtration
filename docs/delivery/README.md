# Delivery

## Local concept page

Acceptance criteria:

- The home page shows the Atlantis mark, the wordmark, and the heading "Cleaner water from every tap in your home."
- Services, water testing, how it works, questions, and the booking form are on the page.
- The footer shows licence number 346051C. The page does not print a business phone number or email address.
- A missing path returns the not-found page.
- Responses include the security headers in `atlantis.security_headers`.

### Manual test path

1. From the repository root, run `powershell -File scripts/run-local.ps1`.
2. Open the printed URL.
3. Confirm the heading, the six services, the test table, and the booking form.
4. Open `/missing`. Expect "Page not found".
5. Narrow the browser to a phone width and confirm the navigation keeps **Book a test** and the sections stack.

Rollback: stop the local process. No infrastructure is created.

## Booking form

Acceptance criteria:

- Phone and email are required. Suburb is optional. The form does not ask for water source or a preferred time.
- A valid booking shows "Thanks. We have your details and will be in touch to confirm a time." The page does not repeat the address that was typed.
- An invalid email is rejected and the message does not repeat the typed value.
- The footer shows licence number 346051C.
- Locally, the booking is appended to `.local/bookings.jsonl`. On AWS, it is stored in `atlantis-filtration-bookings` in ap-southeast-2.

### Manual test path

1. From the repository root, run `powershell -File scripts/run-local.ps1`.
2. Open the contact section. Enter `0400 000 000` and `booking-test@example.com`. Leave suburb blank, and submit.
3. Confirm the thank-you note and that the button stays disabled.
4. Reload, enter a phone number and `not-an-email`, and confirm the form explains the problem without showing `not-an-email` back as a saved value.
5. After a deploy, repeat steps 2 and 3 on `https://atlantisfiltration.com.au`.
6. If an admin address is configured and verified, confirm the alert arrived, then delete the test item. The partition key is `BOOKING`.

Rollback: stop the local process. A local booking file can be deleted. On AWS, remove the test item from the table. To take the form off the public site, publish the previous `frontend/src`. The table is retained if the stack is deleted.

## Admin list

Acceptance criteria:

- `admin.html` shows Date, Phone, Email, and Suburb.
- On this computer it lists `.local/bookings.jsonl` without a password.
- On AWS the same list requires a Cognito sign-in in the `admin` group. A caller without that group gets 401.
- The page does not print the alert inbox.

### Manual test path

1. From the repository root, run `powershell -File scripts/run-local.ps1`.
2. Submit one booking from the contact form.
3. Open `admin.html` on that same local URL. Confirm the row, including the Sydney date and the status Open, and that the page says it is showing bookings saved on this computer.
4. Add a note and choose Mark complete. Confirm the note, its time, and the status Complete. Choose Reopen and confirm it returns to Open.
5. After a deploy, open `https://atlantisfiltration.com.au/admin.html`, sign in with the temporary password Cognito emailed, set a new password and the authenticator app, and confirm the same columns. The sign-in page shows the trident mark and the site colours. If the page says sign-in did not complete, choose Sign in. Forgot password emails a reset code.
6. Sign out and confirm the list is gone.

Rollback: sign out and close the tab. Removing the page is a matter of publishing the previous `frontend/src`. The user pool is deleted with the stack. The bookings table is kept.

## HTTPS site

Acceptance criteria:

- `scripts/deploy-aws.ps1` deploys the certificate in us-east-1, packages the booking function, deploys the Sydney stack, and uploads `frontend/src`.
- `https://atlantisfiltration.com.au` and `https://www.atlantisfiltration.com.au` serve the page.
- The S3 website endpoint is not public.
- The browser shows a valid certificate and redirects HTTP to HTTPS.

### Manual test path

1. Confirm `aws sts get-caller-identity` in the account that owns the hosted zone.
2. Run `powershell -File scripts/deploy-aws.ps1`.
3. Open the printed CloudFront hostname, then the apex URL after DNS settles.
4. Confirm the same heading and licence number as the local page.
5. Open `http://atlantisfiltration.com.au` and confirm it redirects to HTTPS.

Rollback: upload the previous `frontend/src` and invalidate CloudFront. To remove the hosting stack, empty the bucket if you clear the retain setting, delete stack `atlantis-filtration-site`, and leave the domain registration and hosted zone in place. The alias records are part of the stack.

## Residual risk

- The footer shows licence number 346051C. The page does not show a business phone number or email address.
- There is no WAF, no access log, and no uptime alarm. The booking route is throttled at about 2 requests per second for everyone, not per visitor.
- Alerts start after James.Renouf@gmail.com and service@waterrelief247.com.au are verified in SES in ap-southeast-2. Until an address is verified, bookings are saved and the alert to that address is skipped.
- The GitHub role can change records in the existing hosted zone. That is required to point the domain at CloudFront. The role in the account needs a fresh bootstrap before GitHub Actions can publish the booking API.
- The laptop deploy uses the AWS identity already configured on that machine. That identity is not stored in the repository.
