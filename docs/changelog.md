# Changelog

All notable changes to eztuf are documented here.

This changelog is generated from [Conventional Commits](https://www.conventionalcommits.org/)
by [git-cliff](https://git-cliff.org/) when the documentation is deployed.

## Unreleased

### Fixed

- Client metadata refresh now raises `RepositoryError` when refresh is required,
  instead of terminating the host application. Update preparation failures now
  raise `UpdateError`; `download_and_apply_update()` reports success or
  cancellation with a boolean when the installer returns. Both errors inherit
  from the exported `EztufError` base class. This changes previously silent
  failure behavior so applications can handle it explicitly (#38).
