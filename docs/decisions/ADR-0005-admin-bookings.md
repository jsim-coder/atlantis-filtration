# ADR-0005: Admin bookings page behind Cognito

- Status: Accepted
- Date: 2026-11-10

## Context

Saved bookings need a place the business can read later. The alert email is the notice that a booking arrived. It is a poor history: messages get buried, and the DynamoDB console is not an admin screen. The contact details are personal, so the list cannot be a public page or a password written into the HTML.

## Decision

- Serve a dedicated page at `/admin.html` on the same site. The public brochure stays open. The page is not indexed.
- Sign-in is an Amazon Cognito user pool in ap-southeast-2. Self-registration is off. There is one group, `admin`, and two users, `james.renouf@gmail.com` and `service@waterrelief247.com.au`. The pool treats usernames as case insensitive, so either address can be typed in any capitalisation. Cognito emails each address a temporary password. The first sign-in sets a new password and an authenticator app. The app client has no secret and can read `email` and `email_verified`, which the email sign-in scope requires. The browser uses the authorization code flow with PKCE and keeps the ID token in `sessionStorage` for that tab only. The one-time PKCE check is stored for 15 minutes in `sessionStorage`, `localStorage`, and a SameSite cookie, because the authenticator step can send the browser back without the tab storage. If that return cannot be finished, the page starts sign-in once more, then shows Sign in and Forgot password. Forgot password opens Cognito's reset page, which emails a code to the address entered there.
- `GET /api/bookings` uses the HTTP API JWT authorizer. The Lambda also checks that the token's `cognito:groups` claim contains `admin`. A rejected caller gets 401, never 403, because CloudFront would otherwise replace the response with the HTML 404 page.
- The list is a DynamoDB query on partition key `BOOKING`, newest first, up to 100 rows. Each row shows the Sydney date, phone, email, suburb, and whether it is open or complete. It does not show the digit-only phone. The page writes those values as text.
- A signed-in admin can add a note and mark the booking complete, or reopen it. Notes are kept on the same item, up to 20, and each is shown with the Sydney time it was written. `POST /api/bookings/update` is behind the same JWT check. The public booking form cannot set a status or a note.
- The local server returns the same list from `.local/bookings.jsonl` without a login, because that process only listens on `127.0.0.1`. The live list does not.

## Consequences

- Deploy creates the user pool and emails the temporary password. Alerts still go through SES and still need that address verified. The sign-in email is a separate Cognito message.
- The laptop identity still needs permission to create the booking Lambda role before this stack can update. The GitHub deploy policy in git includes the Cognito actions, and the role in the account does not until bootstrap is run again.
- The hosted sign-in page is Cognito's classic page, styled with the site colours and the trident mark. Callback addresses are the apex, `www`, and `http://localhost:8765/admin.html`.
