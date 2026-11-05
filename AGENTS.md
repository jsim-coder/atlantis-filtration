# Atlantis Filtration agent instructions

Atlantis Filtration is an early-stage public website for a Sydney water-filtration business. This repository is the Cursor workspace for that site.

## Source of truth

- Product facts live in `README.md` and `docs/`. Do not invent services, prices, phone numbers, email addresses, or licence numbers.
- The contact lines on the concept page stay as placeholders until a real value is supplied.
- Working principles, security, and testing rules live in `.cursor/rules/`. Follow them on every change.
- Put the public site in `frontend/src/`. Put the local server in `backend/`. Put runbooks and decisions in `docs/`. Put deployment definitions in `infrastructure/`.

## Before changing code

1. Inspect the existing layout and any matching docs.
2. Identify the smallest safe change.
3. Do not add secrets, customer water-test results, or untested production claims.

## After changing code

1. Run the relevant tests and quality checks when they exist.
2. Update documentation for decisions that affect how we build.
3. Call out residual risk and anything left untested.
