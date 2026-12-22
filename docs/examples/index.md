---
hide:
  - navigation
  - toc
---

# Examples

Write the code for your own project, or run the two example scripts.

## 🧩 Build your own example { #build-your-own-example }

Pick a task, set the options and copy the result. Fields start with the
defaults of the current API, so the code only shows what you change.

--8<-- "includes/example-generator.md"

## 📂 Runnable scripts

Two scripts in the
[`examples/`](https://github.com/neuraaak/eztuf/tree/main/examples) folder of
the repository, ported from tufup. Run them from a clone of eztuf.

### 🏗️ Repository workflow

[`examples/repo/repo_workflow_example.py`](https://github.com/neuraaak/eztuf/blob/main/examples/repo/repo_workflow_example.py)
creates a complete example repository: key pairs (two root keys with a
threshold of two), four releases with patches and custom metadata, a required
release, a threshold signature, an expiration refresh and a root key rotation.

```bash
uv run python examples/repo/repo_workflow_example.py
```

The `root`, `root_two` and `targets` keys ask for a password; leave it empty
to keep a key unencrypted. The output goes to `examples/repo/` (ignored by
git): `.tufup-repo-config`, `keystore/` and `repository/`. Delete them before
running the script again.

#### Regenerating the test data

The same script regenerates the test data in `tests/data`, which is never
edited by hand. Set `UPDATE_TEST_DATA` to `keys`, `metadata`, `targets` or
`all`:

```bash
UPDATE_TEST_DATA=all uv run python examples/repo/repo_workflow_example.py
```

In that mode no key is encrypted and metadata expires in 10,000 days, so the
test suite runs without prompts.

### 📱 Client application

[`examples/client/example_app.py`](https://github.com/neuraaak/eztuf/blob/main/examples/client/example_app.py)
is a minimal app at version 1.0 that updates itself from the example
repository. Serve the repository in one terminal, run the app in another:

```bash
uv run python -m http.server -d examples/repo/repository
uv run python examples/client/example_app.py
```

The app passes `1.root.json` as `bootstrap`, finds release 2.0 (the latest
final release), downloads it and installs it in
`examples/client/programs/`. On Windows and macOS it uses the default
installer, which exits the app; elsewhere the example copies the files.
