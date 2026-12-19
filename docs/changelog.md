# Changelog

All notable changes to eztuf are documented here.

This changelog is generated from [Conventional Commits](https://www.conventionalcommits.org/)
by [git-cliff](https://git-cliff.org/) when the documentation is deployed.

## 0.4.1

### Fixed

- Client metadata refresh now raises `RepositoryError` when refresh is required,
  instead of terminating the host application. Update preparation failures now
  raise `UpdateError`; `download_and_apply_update()` reports success or
  cancellation with a boolean when the installer returns. Both errors inherit
  from the exported `EztufError` base class. This changes previously silent
  failure behavior so applications can handle it explicitly (#38).
- Extract tar archives with the data filter and validate zip members before
  extraction (#35).
- Create generated and migrated private keys with owner-only permissions on
  POSIX and reject invalid legacy PBKDF2 iteration counts (#36).
- Snapshot Windows batch installers before UAC, execute them in an
  administrator-only directory, validate paths and quote purge exclusions (#37).
- Exit CLI commands with a nonzero status on failure and reserve tracebacks for
  `--debug` (#39).
