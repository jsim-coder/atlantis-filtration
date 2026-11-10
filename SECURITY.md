# Security policy

## Reporting a vulnerability

Do not report security vulnerabilities through public GitHub issues.

Until a dedicated security contact is established, record suspected vulnerabilities privately and do not include secrets or customer information in repository commits.

## Development requirements

- Do not commit credentials, tokens, private keys, or personal information.
- Use test data only during development. Water-test results from a real address do not belong in this repository.
- The public site stores a booking when a visitor submits the form. Do not treat that form as safe until the server validates it. The Lambda in this repository does that validation.
- The booking list is on `admin.html`. On AWS it requires a Cognito admin sign-in. Do not publish that list without the check.
- Run the test workflow before deployment.
