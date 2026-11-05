# ADR-0003: GitHub OIDC and a Windows deploy script

- Status: Accepted
- Date: 2026-11-05

## Context

Publishing should be one action, preferably GitHub Actions, and it must also be possible from the Windows laptop. Long-lived AWS keys in GitHub are not acceptable.

## Decision

- `scripts/deploy-aws.ps1` deploys the stack and uploads the site with the AWS identity already on the laptop.
- `scripts/bootstrap-github-oidc.ps1` creates, or updates, an IAM role that GitHub can assume with OIDC. The trust policy allows only the `main` branch of the `origin` GitHub repository.
- The role policy is `infrastructure/github-deploy-policy.json` with the account id and hosted zone id filled in at bootstrap. The filled policy is not committed.
- `.github/workflows/deploy-site.yml` assumes that role and runs `scripts/deploy-site.sh`. Manual run is **Actions → Deploy site → Run workflow**. A matching push to `main` also deploys.
- The workflow rejects a role ARN that is not `atlantis-filtration-github-deploy`.

## Consequences

- GitHub never holds an access key for this site.
- The first GitHub deploy cannot create its own trust relationship. The laptop bootstrap is that one-time step.
- The role can change records in the one hosted zone and can manage this stack, this bucket, and CloudFront. CloudFront's API does not scope every call to a single distribution, so those actions are on `*`. The trust policy is what keeps other repositories out.
- The laptop identity used for `deploy-aws.ps1` is outside the repository. If that identity is an administrator, the script can do more than the GitHub role. Prefer the GitHub role for repeat publishes.
