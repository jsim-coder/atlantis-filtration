# Deploy

The site stack is `atlantis-filtration-site` in **ap-southeast-2**. That stack creates the private bucket, CloudFront distribution, and DNS aliases. The certificate stack is `atlantis-filtration-certificate` in us-east-1, because CloudFront only accepts custom-domain certificates from that region. The public hosted zone for `atlantisfiltration.com.au` must already exist in the same account. The scripts look it up. They do not create a zone, and they do not change the domain registration nameservers.

## Cost

While traffic is low, the bill should be the hosted zone you already pay for, plus a few cents of S3 and CloudFront after the free tier. ACM certificates are free. Lambda, DynamoDB, NAT, and WAF are not part of this stack. Each deploy sends one CloudFront invalidation. The first 1,000 invalidation paths in a month are free.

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

A push to `main` that changes `frontend/`, `infrastructure/site.yaml`, or the deploy workflow also publishes. The role trust policy allows only `refs/heads/main` on the GitHub repository named by `origin`. No access key is created.

If `AWS_DEPLOY_ROLE_ARN` is missing, the workflow stops before it calls AWS and prints the bootstrap command.

## Rollback

- Content: check out the previous page, run `scripts/deploy-aws.ps1` again, and wait for the invalidation.
- Hosting: delete `atlantis-filtration-site` in ap-southeast-2, then `atlantis-filtration-certificate` in us-east-1. The bucket is retained so a stack delete does not fail on leftover files. Empty and delete `atlantis-filtration-site-<account-id>` afterwards if you want it gone. Leave the hosted zone and the domain registration.

## If the first deploy fails

- Certificate validation stays in progress when the hosted zone's nameservers are not the ones on the domain registration. Check Route 53 domain registration and the hosted zone NS records. Do not create a second hosted zone.
- A missing hosted zone stops the script before CloudFormation starts.
- CloudFront takes several minutes on the first create. Leave the script running. `aws cloudformation deploy` waits.
