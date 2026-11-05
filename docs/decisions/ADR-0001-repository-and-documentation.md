# ADR-0001: Repository and documentation structure

- Status: Accepted
- Date: 2026-11-05

## Context

Atlantis Filtration will be developed incrementally in Cursor, in the same way as Mitigate. The GitHub repository is private. The working machine is Windows.

## Decision

Use the Mitigate layout: `frontend/`, `backend/`, `infrastructure/`, `docs/`, `scripts/`, and `.cursor/rules/`.

Product facts, architecture, delivery notes, operations, and decisions are Markdown in the repository. Cursor rules are `.mdc` files. Secrets, customer water-test results, and private working notes stay out of git.

Python is the language for the local server and tests. The public page is HTML, CSS, and a small script because that is what the concept page is.

## Consequences

- The repository can be reviewed and deployed without a second source of truth.
- Sensitive information can still be committed by mistake. `.gitignore` excludes `.env`, keys, and local scratch folders. Review every commit.
- The layout has a backend before there is an API, so a later booking endpoint has an obvious home.
