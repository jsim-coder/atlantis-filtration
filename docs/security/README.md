# Security

The public policy is in `SECURITY.md`.

## What this release protects

- TLS at CloudFront, minimum TLS 1.2, HTTP redirected to HTTPS.
- The origin bucket is private. The only reader is this CloudFront distribution.
- Security headers: Content-Security-Policy, HSTS, nosniff, frame denial, referrer policy, permissions policy, and cross-origin isolation headers.
- The page script reads text already on the page and writes it to the clipboard. It does not insert HTML.
- GitHub deploys assume a role with web identity. The trust policy allows `main` on this GitHub repository only. The policy file in git has account and zone placeholders; the bootstrap script fills them into IAM and does not commit the result.
- Deploy refuses to upload if the bucket name is not `atlantis-filtration-site-` plus the account id.

## What is intentionally deferred

- AWS WAF is not attached. A web ACL has a monthly base charge that is larger than the rest of this site while the page has no login and no write API. Add a rate-based rule when a form or account exists, or if the access logs show abuse.
- Shield Advanced is not used. CloudFront still has the standard Shield protection that comes with the service.
- Access logs are off so an idle site does not create a second bucket of log objects. Turn them on before a production launch.
- Google Fonts is loaded so the page matches the concept. That host sees the visitor IP address. Self-hosting the font files would remove that request.
- HSTS includes subdomains. A later host on this domain name will also be expected to use HTTPS.
- Mapping origin 403 responses to the 404 page hides a broken bucket policy as a missing page. Check the CloudFront URL and the bucket policy if every path 404s.

## Content security policy

`style-src` allows inline styles because the concept page uses them. `script-src` allows only this site. `form-action` and `connect-src` are `'none'` because the page does not submit data.
