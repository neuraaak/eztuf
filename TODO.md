# TODO

Progress of the tufup port is tracked in the
[tufup port milestone](https://github.com/neuraaak/eztuf/milestone/1).

## tufup port (target 0.1.0)

Ordered: each step starts from a green test suite.

- [x] Import tufup 0.9.0 as a baseline on python-tuf 4 · [#4](https://github.com/neuraaak/eztuf/issues/4)
- [x] Move key handling to the securesystemslib Signer API · [#5](https://github.com/neuraaak/eztuf/issues/5)
- [x] Migrate key files created by tufup · [#6](https://github.com/neuraaak/eztuf/issues/6)
- [x] Upgrade to python-tuf 7 and securesystemslib 1.x · [#7](https://github.com/neuraaak/eztuf/issues/7)
- [x] Adapt `Client` to the python-tuf 7 `Updater` API · [#8](https://github.com/neuraaak/eztuf/issues/8)
- [x] Replace `AuthRequestsFetcher` with a urllib3 fetcher · [#9](https://github.com/neuraaak/eztuf/issues/9)
- [x] Bring the ported code to project standards · [#10](https://github.com/neuraaak/eztuf/issues/10)

## CI

- [x] Run the test matrix on Windows again · [#11](https://github.com/neuraaak/eztuf/issues/11)
- [ ] Run the test matrix on macOS again (deferred) · [#23](https://github.com/neuraaak/eztuf/issues/23)

## Documentation

- [x] Add the API reference and port the tufup usage guide · [#12](https://github.com/neuraaak/eztuf/issues/12)
- [x] Port the tufup repository and client examples · [#13](https://github.com/neuraaak/eztuf/issues/13)

## Tooling

- [x] Add import-linter layer contracts · [#14](https://github.com/neuraaak/eztuf/issues/14)
