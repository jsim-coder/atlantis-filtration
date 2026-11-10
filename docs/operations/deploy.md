# Deploy

The site stack is `atlantis-filtration-site` in **ap-southeast-2**. That stack creates the private bucket, CloudFront distribution, and DNS aliases. The certificate stack is `atlantis-filtration-certificate` in us-east-1, because CloudFront only accepts custom-domain certificates from that region. The public hosted zone for `atlantisfiltration.com.au` must already exist in the same account. The scripts look it up. They do not create a zone, and they do not change the domain registration nameservers.

## Cost

While traffic is low, the bill should be the hosted zone you already pay for, plus a few cents of S3 and CloudFront after the free tier. ACM certificates are free. The booking table is on-demand, so an idle table is not charged for reads or writes. That is not the provisioned always-free tier. Lambda is charged per request after its free tier. WAF and NAT are not part of this stack. Each deploy sends one CloudFront invalidation. The first 1,000 invalidation paths in a month are free. Do not assume an SES price. Each saved booking sends one message to each configured inbox, and only after the sender address is verified.

## Booking alerts

The default alert inboxes are `James.Renouf@gmail.com` and `service@waterrelief247.com.au`. The first address is the sender. That sender identity is already verified in Amazon SES in ap-southeast-2, so the stack does not create it again. The deploy creates an SES identity for the second address and Amazon emails it a verification link. Bookings are saved either way. Alerts to an inbox start after that inbox is verified.

To add another inbox later, keep the first address as the sender and do not put spaces around the commas:

```powershell
$env:ATLANTIS_BOOKING_NOTIFY_EMAIL = "James.Renouf@gmail.com,service@waterrelief247.com.au,the-next-address"
powershell -File scripts/deploy-aws.ps1
```

Verify each extra address in SES while the account remains in the sandbox. The function does not email the visitor.

To check the path, submit one booking with a clearly fake phone number and email address. Confirm the inbox. Then delete that item from `atlantis-filtration-bookings`. The partition key is `BOOKING`.

## Admin sign-in

The same deploy creates a Cognito user pool and emails `james.renouf@gmail.com` and `service@waterrelief247.com.au` a temporary password from Cognito, separate from the SES verification message. Either address can be typed in any capitalisation. Open `https://atlantisfiltration.com.au/admin.html`, sign in, choose a new password, and add an authenticator app. The sign-in page uses the site colours and the trident mark. If that return says sign-in did not complete, choose Sign in again. Forgot password emails a reset code to the address entered on the Cognito page. The list shows the Sydney date, phone, email, suburb, and whether the booking is open or complete. From that page you can add a note and mark the booking complete. Check the spam folder if the temporary password does not arrive. The sign-in page is Cognito's, and the app client has no secret.

## From this laptop

1. Install the AWS CLI and Python 3.11 or newer.
2. Sign in so `aws sts get-caller-identity` succeeds in the account that owns the hosted zone. The identity needs permission to create this stack. An administrator identity is enough for the first ideation deploy. A tighter policy is the rendered form of `infrastructure/github-deploy-policy.json`.
3. From the repository root:

```powershell
powershell -File scripts/deploy-aws.ps1
```

4. Open the CloudFront hostname the script prints. Then open `https://atlantisfiltration.com.au` once the alias has propagated.

Set `ATLANTIS_DOMAIN` only if the page should be published on a different name that already has a public hosted zone.

## One-click GitHub deploy

1. With an identity that can create IAM roles, run:

```powershell
powershell -File scripts/bootstrap-github-oidc.ps1
```

2. In GitHub, open **Settings → Secrets and variables → Actions → Variables**.
3. Create `AWS_DEPLOY_ROLE_ARN` with the role ARN the script prints.
4. Open **Actions → Deploy site → Run workflow** on `main`.

A push to `main` that changes `frontend/`, the booking function, `infrastructure/site.yaml`, or the deploy workflow also publishes. The role trust policy allows only `refs/heads/main` on the GitHub repository named by `origin`. No access key is created.

The role created before bookings existed cannot create the function, table, or API. Run the bootstrap script again before the next GitHub deploy so the inline policy picks up `infrastructure/github-deploy-policy.json`.

If `AWS_DEPLOY_ROLE_ARN` is missing, the workflow stops before it calls AWS and prints the bootstrap command.

## Rollback

- Content: check out the previous page, run `scripts/deploy-aws.ps1` again, and wait for the invalidation.
- Hosting: delete `atlantis-filtration-site` in ap-southeast-2, then `atlantis-filtration-certificate` in us-east-1. The bucket and the bookings table are retained so a stack delete does not throw away saved bookings or fail on leftover files. Empty and delete `atlantis-filtration-site-<account-id>` afterwards if you want the files gone. Delete `atlantis-filtration-bookings` only when the saved bookings are no longer needed. Leave the hosted zone and the domain registration.

## If the first deploy fails

- Certificate validation stays in progress when the hosted zone's nameservers are not the ones on the domain registration. Check Route 53 domain registration and the hosted zone NS records. Do not create a second hosted zone.
- A missing hosted zone stops the script before CloudFormation starts.
- CloudFront takes several minutes on the first create. Leave the script running. `aws cloudformation deploy` waits.
- Creating the booking function needs permission to create the IAM role `atlantis-filtration-booking` (`iam:CreateRole`, `iam:AttachRolePolicy`, `iam:PutRolePolicy`, `iam:PassRole`, and `iam:GetRole` on that role). Without that, CloudFormation rolls the site stack back and does not upload the new page. The bookings table is retained if it was created. Delete the empty table `atlantis-filtration-bookings` before the next attempt so the name is free.
