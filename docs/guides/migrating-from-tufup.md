# Migrating from tufup

eztuf is a fork of tufup 0.9.0 updated for python-tuf 7. Existing tufup
repositories keep working: the metadata is read as is. Three things change.

## 🔁 Package name

Replace `tufup` by `eztuf` in imports and on the command line:

```python
from eztuf.client import Client
from eztuf.repo import Repository
```

The on-disk names stay those of tufup, so existing repositories and installed
clients need no change: the `.tufup-repo-config` configuration file, the
`tufup` key in custom target metadata, the `tufup` extract directory and the
`tufup*.bat` install scripts on Windows.

## 🔑 Key files

securesystemslib 1.0 dropped the key file format tufup used. Convert the key
files once with `eztuf migrate-keys`, which keeps the key IDs so the published
root metadata still verifies:

```bash
eztuf migrate-keys <tufup_keys_dir> <new_keys_dir>
```

See [Key files](../key-files.md#key-files-created-by-tufup) for the details.

## 🌐 Client downloads

python-tuf 6 moved downloads from requests to urllib3, and eztuf follows:

- `session_auth` still accepts `(username, password)` tuples (HTTP basic
  authentication). `requests.auth.AuthBase` objects are no longer accepted:
  pass the headers to send instead, for example
  `{"https://example.com": {"Authorization": "Bearer <token>"}}`.
- `AuthRequestsFetcher` is replaced by `AuthUrllib3Fetcher`. For credentials
  that change between requests, subclass it and override `auth_headers`.
- python-tuf 6 also uses the system certificate store.

## 🛡️ Trusted root (recommended)

`Client` accepts a new `bootstrap` argument, the content of the root metadata
shipped with the app (see [Client usage](client.md)). Without it the client
behaves as in tufup and reads `root.json` from `metadata_dir`.
