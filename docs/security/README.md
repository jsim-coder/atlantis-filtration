# Security

The public policy is in `SECURITY.md`.

## What this release protects

- TLS at CloudFront, minimum TLS 1.2, HTTP redirected to HTTPS.
- The origin bucket is private. The only reader is this CloudFront distribution.
- Security headers: Content-Security-Policy, HSTS, nosniff, frame denial, referrer policy, permissions policy, and cross-origin isolation headers.
- The page script posts the booking form and writes the result with text only. It does not insert HTML.
- The booking function checks the phone number, email address, and length. Suburb is optional. It stores the booking and does not write the visitor's details to the log. A hidden field catches simple bots. The API allows about 2 requests per second, with a burst of 5.
- GitHub deploys assume a role with web identity. The trust policy allows `main` on this GitHub repository only. The policy file in git has account and zone placeholders; the bootstrap script fills them into IAM and does not commit the result.
- Deploy refuses to upload if the bucket name is not `atlantis-filtration-site-` plus the account id.

## What is intentionally deferred

- AWS WAF is not attached. A web ACL has a monthly base charge that is still larger than the rest of this site. The booking route has a small API throttle instead. Add a rate-based rule if the throttle is not enough.
- Shield Advanced is not used. CloudFront still has the standard Shield protection that comes with the service.
- Access logs are off so an idle site does not create a second bucket of log objects. Turn them on before a production launch.
- Google Fonts is loaded so the page matches the concept. That host sees the visitor IP address. Self-hosting the font files would remove that request.
- HSTS includes subdomains. A later host on this domain name will also be expected to use HTTPS.
- Mapping origin 403 responses to the 404 page hides a broken bucket policy as a missing page. Check the CloudFront URL and the bucket policy if every path 404s. The booking function avoids status 403 so a failed booking is not replaced by that page.
- Booking alerts go to the addresses in `NotifyEmail`. The default list is James.Renouf@gmail.com and service@waterrelief247.com.au. The first address is the sender. The visitor's details are not written to the log.
- `admin.html` lists bookings only after Cognito sign-in. The API checks the JWT and the `admin` group. The page keeps the ID token in the tab session and writes the rows as text. Notes and the complete flag are stored on the booking and are not written to the log or the alert email. The local server shows the local file without a login because it listens only on `127.0.0.1`.

## Content security policy

`style-src` allows inline styles because the concept page uses them. `script-src` allows only this site. `form-action` allows this site. `connect-src` allows this site and the Cognito sign-in host in ap-southeast-2, so the admin page can exchange its login code.
