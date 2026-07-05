# Security Policy

FlowXMaster uses external services and local CFD tooling. Treat all provider credentials and platform credentials as sensitive.

## Do Not Publish

- API keys
- Tokens
- Account names and passwords
- Access keys or app keys
- Private service URLs
- Local private paths
- Logs that may contain request or credential metadata

## If a Secret Is Exposed

Immediately revoke or rotate the exposed credential with the provider or platform that issued it. Removing the value from Git history is not enough once it has been published.

## Reporting a Security Issue

For now, contact the maintainer directly. A dedicated security contact may be added before public release.
