# Key files

eztuf signs repository metadata with Ed25519 keys, through the
[securesystemslib](https://github.com/secure-systems-lab/securesystemslib)
`Signer` API (`CryptoSigner`). Each key is a pair of files in the keystore.

## 📁 File names

For a key named `<key_name>` (by default, the name of its role):

| File                        | Content     |
| :-------------------------- | :---------- |
| `<keys_dir>/<key_name>`     | private key |
| `<keys_dir>/<key_name>.pub` | public key  |

Private keys can be moved to other directories, for example offline storage:
signing looks for a file named `<key_name>` in the directories it is given,
recursively. Public keys stay in the keystore.

## 🔑 Private key

A PEM file in PKCS#8 format:

- **encrypted** (`-----BEGIN ENCRYPTED PRIVATE KEY-----`) when the key is
  listed in `encrypted_keys`. The password is asked when the key is created
  and each time it is used. An empty password leaves the key unencrypted.
- **unencrypted** (`-----BEGIN PRIVATE KEY-----`) otherwise, for automated
  signing of online roles such as `snapshot` and `timestamp`.

## 🔓 Public key

A JSON file with the key fields as they appear in root metadata, plus the key
ID:

```json
{
 "keyid": "da51f083b39157beb36d2d8a467155167762268278ed331f13f216fe61a2763b",
 "keytype": "ed25519",
 "keyval": {
  "public": "5800e6ba018768ee7a82e1c59b98aa1bfcbe1c8bd7090e94eb27725c38ffd494"
 },
 "scheme": "ed25519"
}
```

The key ID is stored rather than recomputed, so that signatures keep the ID
under which root metadata lists the key.

## ⚠️ Key files created by tufup

tufup stored both keys in the legacy securesystemslib JSON format, encrypted
private keys included. eztuf does not read that format: convert the files once
with the `migrate-keys` command.

```bash
eztuf migrate-keys <tufup_keys_dir> <new_keys_dir>
```

The command:

- searches `<tufup_keys_dir>` recursively and writes each converted file to
  `<new_keys_dir>` under the same relative path; other files are skipped
- keeps the key IDs, so the `root.json` files that tufup published still
  verify
- asks for the password of each encrypted private key, and encrypts the
  converted key again with the same password
- never modifies the original files, and stops before writing anything if a
  converted file already exists

Run it once for each directory that holds tufup keys, for example the keystore
and each offline private key directory. Then point `keys_dir` in the
repository configuration, and the key directories passed to the `targets`,
`keys` and `sign` commands, to the converted files.
