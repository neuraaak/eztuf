# Roadmap

## 📍 Current state

Version 1.0 establishes a stable documented Python API after the python-tuf 7
port, explicit library interactions, type annotations, packaging corrections
and conservative archive cache retention. Windows and Linux CI cover Python
3.13–3.15, native updater builds and distribution verification.

The optional Rust installer is stable on Windows and Linux. Windows operation
was manually validated by the maintainer with version 0.4; a fresh test on the
1.0 release branch is planned during review. See the
[API compatibility policy](api/index.md#compatibility-policy).

## ✅ tufup port (0.1.0)

- [x] Port the tufup code base to eztuf.
- [x] Update it for recent python-tuf releases (7.x).
- [x] Port the tufup test suite.
- [x] Convert tufup key files (`eztuf migrate-keys`).
- [x] Document the public API, with a generated API reference.
- [x] Add runnable examples.
- [x] Run the test matrix on Windows again.

## 🧭 Next steps

- [ ] Run the test matrix on macOS again ([#23](https://github.com/neuraaak/eztuf/issues/23)).
- [ ] Add a terminal demo and an interactive configuration generator
  ([#34](https://github.com/neuraaak/eztuf/issues/34)).

Progress is tracked in the
[issues](https://github.com/neuraaak/eztuf/issues) of the repository.
