# Security Policy

## Important Notice

- Neither `kylix-cli` nor the underlying [Kylix](https://github.com/crane-valley/kylix) library has had an independent security audit.
- This software is experimental and is NOT intended for production use; do not use it to protect production secrets.

## Supported Versions

Only the `main` branch receives fixes. `v0.5.3` and earlier, including the current pre-built binaries, receive no fixes and have the known issues listed in the Unreleased Security section of [CHANGELOG.md](CHANGELOG.md).

| Version | Supported |
| ------- | --------- |
| `main` (unreleased) | Yes: fixes land here |
| `<= 0.5.3` (including current pre-built binaries) | No: unpatched; see [CHANGELOG.md](CHANGELOG.md) |

## Reporting a Vulnerability

Please do NOT report security vulnerabilities through public GitHub issues.

Use GitHub private vulnerability reporting on this repository: Security tab -> "Report a vulnerability".

Include the following details where possible:

- `kylix-cli` version or commit
- Operating system
- Command line used
- Step-by-step instructions to reproduce the issue
- Impact assessment

## Scope

- **In scope**: The CLI in this repository (`crane-valley/kylix-cli`), such as key and secret file handling, output of secrets, and input parsing.
- **Out of scope**: Issues in the underlying cryptographic library belong in [crane-valley/kylix](https://github.com/crane-valley/kylix) and should be reported per its [SECURITY.md](https://github.com/crane-valley/kylix/blob/main/SECURITY.md).
