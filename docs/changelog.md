# Changelog

All notable changes to eztuf are documented here.

This changelog is generated from [Conventional Commits](https://www.conventionalcommits.org/)
by [git-cliff](https://git-cliff.org/) when the documentation is deployed.

## 1.2.1

- Add the eztuf logo to the README, so that it shows on PyPI, and to the
  documentation site, with a matching favicon.

## 1.2.0

- Choose the layout of the native updater window with `gui_layout`: `centered`
  (icon in a progress ring), `split` (side panel and list of steps) or `compact`
  (notification in the top right corner of the screen). The default, `classic`,
  is unchanged.

## 1.1.0

- Translate the native updater window into English and French. It follows the
  system language by default, and uses English when there is no translation: the
  window was always in French before. Set `gui_language` to choose.
- Choose the shape of the buttons with `gui_buttons`: `rounded`, `pill` or
  `square`.
- Show the application's own PNG or ICO icon instead of its initial with
  `gui_icon`.
- Decorate the window with `gui_background`: `cubes`, `data`, `matrix`, `ripple`
  (follows the mouse), `contours`, `circuit` or `orbits`. The default remains a
  plain background.

## 1.0.2

- Bundle the Inter font in the native updater window, with medium-weight titles
  and primary buttons.
- Raise the contrast of the inactive step labels to WCAG AA in both themes, and
  use one palette for text, separator and secondary buttons.
- Show the technical details in a monospaced font.

## 1.0.1

- Reject an invalid repository config file at the start of
  `Repository.publish_changes()`, before any metadata is signed or written
  (#67).
- Rewrite the repository config file on publish only when its content changes
  (#68).

## 1.0.0

- Promote the documented Python API to stable and declare
  `Development Status :: 5 - Production/Stable`.
- Establish compatibility within 1.x, retaining existing deprecated aliases.
- Return `False` when the native GUI is closed before confirmation, including
  cancellation in the legacy fallback; preserve `SystemExit(0)` on acceptance.
  Custom installers may return `False` to cancel, while existing `None` results
  continue to report handoff.
- Restart native GUI updates with the original executable, arguments and
  working directory by default. Override the complete command with
  `restart_command=[executable, ...]`, or disable relaunch with `[]`.
- Center the native updater window on the primary monitor at startup where
  the windowing backend supports placement.
- Windows and Linux remain the tested platforms; the optional Rust installer
  is also declared stable.

Users upgrading from before 0.5 should review the
[0.5 migration guide](guides/migrating-to-0.5.md).

## 0.5.1

- Restrict source distributions to release inputs, include native Rust sources,
  embed CycloneDX dependency inventories in wheels, and correct classifiers (#47).
- Clean verified superseded archives after a successful update check while
  preserving retry inputs and active installer staging (#58).

## 0.5.0

- Load repository tools only when the CLI is invoked; extend import contracts (#42).
- Split repository internals behind stable public imports, export GUI startup
  errors, and deprecate inherited internal names (#43).
- Replace library stdin/password prompts with explicit directory, overwrite,
  password/provider and confirmation options; retain terminal prompts in the CLI (#45).
- Reject malformed repository configuration and explicit target identities, and
  warn about remote HTTP basic authentication (#46).
- Annotate the public API, publish callback/role setting types, use lazy logging,
  enable additional lint rules, and restrict ty's import root (#44).

See the [0.5 migration guide](guides/migrating-to-0.5.md) before upgrading
applications that relied on implicit prompts or permissive configuration.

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
