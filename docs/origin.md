# Origin and credits

## 🙏 tufup

eztuf is a fork of [**tufup**](https://github.com/dennisvang/tufup), created
by Dennis ([@dennisvang](https://github.com/dennisvang)) and released under the
MIT license. tufup does all the design work this project builds on. The
original copyright notice is kept in
[LICENSE](https://github.com/neuraaak/eztuf/blob/main/LICENSE).

## 🔀 Why a fork

eztuf exists to keep up with recent
[python-tuf](https://github.com/theupdateframework/python-tuf) releases:
tufup supports python-tuf up to 4.0, and python-tuf has since reached 7.x.

## ↔️ Differences from tufup

eztuf reads repositories created with tufup as they are. Key files are
converted once, see [Migrating from tufup](guides/migrating-from-tufup.md).
The client API changes in one place:

- **`session_auth`**: the client downloads with urllib3, as python-tuf does
  since 6.0, instead of requests. A `(username, password)` tuple still sends
  HTTP basic authentication. `requests.auth.AuthBase` objects are no longer
  accepted: pass the headers to send instead, for example
  `{"https://example.com": {"Authorization": "Bearer <token>"}}`. For
  credentials that change between requests, subclass `AuthUrllib3Fetcher`
  and override `auth_headers`.

## 🔐 The Update Framework

[The Update Framework (TUF)](https://theupdateframework.io/) is a
specification for securing software update systems. python-tuf is its
reference implementation. eztuf builds on python-tuf and does not implement
the specification itself.
