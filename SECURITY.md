# Security policy

## Reporting a vulnerability

Do not report security vulnerabilities through public GitHub issues.

Until a dedicated security contact is established, record suspected vulnerabilities privately and do not include secrets or customer information in repository commits.

## Development requirements

- Do not commit credentials, tokens, private keys, or personal information.
- Use test data only during development. Water-test results from a real address do not belong in this repository.
- The public site is static. Do not treat a future form as safe until the server validates and stores it.
- Run the test workflow before deployment.
