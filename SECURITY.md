# Security Policy

## Supported Versions

| Version | Supported |
|---|---|
| 0.x | :white_check_mark: |
| Older | :x: |

## Reporting a Vulnerability

Please **do not** open a public issue for security problems.

Report it privately through GitHub's
[Private Vulnerability Reporting](https://github.com/neuraaak/eztuf/security/advisories/new)
(**Security** tab → **Report a vulnerability**).

Include, if possible:

- a description of the issue and its impact;
- steps or a minimal example to reproduce it;
- the affected version(s).

You can expect an acknowledgement within 7 days. Once the issue is confirmed,
a fix is prepared and released, and the advisory is published with credit to
the reporter unless they prefer to stay anonymous.

## Elevated Windows installation

The batch installer snapshots its script before the UAC prompt. An elevated
PowerShell process writes that snapshot under Program Files in a directory
owned by Administrators, accessible only to Administrators and SYSTEM, and
runs it with command autorun and delayed expansion disabled. The original
user-writable script is never executed with administrator privileges.

The application must still protect extracted update files from local
modification before the elevated copy runs. Custom batch templates and raw
robocopy option overrides are trusted executable input supplied by the caller.
Paths containing percent signs, quotes, line breaks or NUL are rejected;
ordinary spaces and ampersands are supported inside quoted paths.
