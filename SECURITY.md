# Security

This library is experimental. Send reports for the current `main` branch, or include the older revision where you found the problem. Do not use it for production.

## Report a vulnerability

Use [GitHub's private vulnerability reporting form](https://github.com/magimetal/blood-codex/security/advisories/new). If the form is not available, open an issue asking for a private contact. Do not include the vulnerability details in that issue.

Include the affected commit, Blood version, operating system and steps to reproduce the problem with synthetic data. Remove credentials and private content from logs.

## Known limits

- Live TLS and PKCE use OpenSSL through the native code in [secure.c](secure.c). There is no fallback to Blood TLS. This integration and its Blood dependencies are unaudited.
- Review `secure.c` before you grant `allow_ffi`. Keep OpenSSL and macOS updated.
- Never attach `Tokens`, serialized credentials or authorization callback URLs to a report.
