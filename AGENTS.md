# AGENTS.md — eztuf

Fichier de référence autonome pour les agents IA travaillant sur ce repo.
Lire entièrement avant toute modification.

---

## Identité du projet

| Champ           | Valeur                                                                                          |
| --------------- | ----------------------------------------------------------------------------------------------- |
| **Nom**         | eztuf                                                                                           |
| **Version**     | 1.0.2 (source de vérité : `pyproject.toml`)                     |
| **Python**      | ≥ 3.13                                                                                          |
| **Licence**     | MIT (notice d'origine de tufup conservée dans `LICENSE`)                                        |
| **Description** | Mises à jour automatiques d'applications sur python-tuf. Fork de tufup porté vers python-tuf 7. |
| **Upstream**    | <https://github.com/dennisvang/tufup> (0.9.0, python-tuf 4.0)                                   |
| **PyPI**        | <https://pypi.org/project/eztuf/>                                                               |
| **Repo**        | <https://github.com/neuraaak/eztuf>                                                             |
| **Docs**        | <https://neuraaak.github.io/eztuf/>                                                             |

---

## État : API Python stable, maintenance active

Le portage de tufup 0.9.0 vers python-tuf 7 est terminé. Le client vérifie les
mises à jour avec TUF, extrait les archives dans un répertoire isolé par
installation et peut passer la main à un installateur Rust autonome avec GUI.
Les corrections de sécurité et de gestion des erreurs sont livrées en 0.4.1.
La version 1.0 stabilise l’API Python documentée pour la série 1.x, sans
rupture de l’API 0.5 ; elle corrige aussi le retour booléen après annulation
de la GUI (False). Par défaut, la GUI relance l’application avec sa commande,
ses arguments et le répertoire courant au handoff ; `restart_command` remplace
la commande complète et `[]` désactive la relance. Les alias dépréciés restent présents
en 1.x. L’installateur Rust est également stable sur Windows et Linux ; le
mainteneur a validé Windows en 0.4 et prévoit un nouveau test sur cette branche
pendant la review. Les interfaces internes, dont le protocole IPC Rust, restent
hors de l’engagement de compatibilité de l’API Python. La CI macOS est informative.
La feuille de route et les issues ouvertes sont dans [TODO.md](TODO.md).

Par défaut, garder une PR ciblée. Un regroupement explicitement demandé peut
traiter plusieurs issues avec un commit par issue. Les changements de CI,
tests et documentation seuls ne nécessitent pas de bump ; ne pas modifier la
version sans demande ou changement livrable le justifiant.

### Changements python-tuf 4 → 7 à connaître

| Version              | Impact sur eztuf                                                                               |
| -------------------- | ---------------------------------------------------------------------------------------------- |
| tuf 5                | exige securesystemslib 1.0 : `interface`, `SSlibSigner`, `from_securesystemslib_key` supprimés |
| securesystemslib 1.0 | ancien format de fichier de clés abandonné → `CryptoSigner`, clés PEM PKCS#8                   |
| tuf 6                | ngclient passe à urllib3, `RequestsFetcher` déprécié et non exporté, certificats du système    |
| tuf 7                | `Updater()` exige l'argument `bootstrap` (`None` = ancien comportement)                        |

### Compatibilité avec tufup (décidé)

eztuf reprend les dépôts créés avec tufup : les métadonnées TUF sont relues
telles quelles, les fichiers de clés sont convertis une fois par une commande
de migration (#6). L'ancien format de clés n'est lu nulle part ailleurs. Les
identifiants de clés doivent rester identiques, sinon les `root.json` publiés
ne vérifient plus.

---

## Architecture actuelle

Le package conserve les modules hérités de tufup et ajoute le handoff natif :

```text
src/eztuf/
├── __init__.py             # API publique et wrapper CLI paresseux
├── _cli_main.py            # dispatcher CLI chargé à la demande
├── __main__.py             # python -m eztuf
├── _version.py
├── types.py                # Installer, Theme, PasswordProvider, RolesDict
├── exceptions.py           # EztufError, RepositoryError, UpdateError
├── updater.py              # ressources natives et protocole GUI
├── common.py               # TargetMeta, Patcher, BinaryDiff
├── client.py               # Client (sous-classe de tuf.ngclient.Updater), fetcher
├── repo/
│   ├── __init__.py         # façade publique stable
│   ├── _repository.py      # orchestration Repository
│   ├── _keys.py            # clés et signers
│   ├── _roles.py           # métadonnées TUF
│   ├── _archive.py         # création des archives
│   ├── _config.py          # validation et lecture des attributs
│   ├── _base.py, _types.py # infrastructure et constantes
│   ├── migrate.py          # migration des clés tufup (eztuf migrate-keys)
│   └── _cli.py             # commande eztuf (argparse), interne
└── _utils/                 # interne
    ├── __init__.py         # saisies interactives, log_print
    └── platform_specific.py  # installateurs historiques Windows / macOS
```

Le moteur Rust est dans `src/updater/` (CLI) et `src/updater/gui/` (GUI),
avec deux manifests et lockfiles Cargo. `bin/<target>/` reçoit leurs binaires
Windows et Linux, embarqués par le build Python. `rust-toolchain.toml` fixe
Rust 1.100.1 et les composants rustfmt/clippy. Le MSRV déclaré dans les crates
est distinct de cette version de build ; son contrôle reste à ajouter si l'on
veut garantir toute la plage de compatibilité Rust.

Couches vérifiées par import-linter (`poe imports`) : `__main__` → `_cli_main`
→ `client | repo` → `common | updater` → `_utils | exceptions | types`.
Le client et l'updater ne peuvent importer `repo`. Dans `repo` : `_cli` →
`_repository | migrate` → `_roles | _archive | _config` → `_keys` →
`_base | _types`. Les types utilisés uniquement dans les annotations sont
importés sous `TYPE_CHECKING`.

Les API de bibliothèque ne lisent pas stdin : mots de passe, créations de
répertoires, remplacements et confirmations sont explicites. La CLI fournit
ses callbacks. Voir [le guide de migration 0.5](docs/guides/migrating-to-0.5.md).

Les modules publics déclarent `__all__` ; les modules internes sont préfixés
par `_` et ne font pas partie de l'API.

---

## Commandes de validation

```bash
uv sync --locked --group dev
uv run poe check        # format-check + lint + typecheck + imports + test
uv run poe lint-fix     # corrige automatiquement
uv run poe test-unit    # tests unitaires seuls, sans seuil de couverture
uv run poe test-ci      # suite complète, seuil de couverture CI à 85 %
uv run poe security     # bandit + pip-audit
uv run poe docs-build   # build Zensical en mode strict
```

Installer rustup pour utiliser le toolchain épinglé, puis exécuter les mêmes
contrôles que le workflow `05-build-updater.yml` :

```bash
rustup show active-toolchain
cargo fmt --manifest-path src/updater/Cargo.toml --check
cargo fmt --manifest-path src/updater/gui/Cargo.toml --check
cargo clippy --manifest-path src/updater/Cargo.toml --locked --all-targets -- -D warnings
cargo clippy --manifest-path src/updater/gui/Cargo.toml --locked --all-targets -- -D warnings
cargo test --manifest-path src/updater/Cargo.toml --locked
cargo test --manifest-path src/updater/gui/Cargo.toml --locked
```

La GUI exige les bibliothèques graphiques natives ; voir `CONTRIBUTING.md`.

- Le seuil de couverture est défini uniquement dans `poe test-ci` (85 %).
  Les commandes locales et les rapports des docs ne l'appliquent pas.
- `tests/conftest.py` marque `unit` les tests sans catégorie explicite.
  `integration` couvre les processus/installateurs réels et builds de package ;
  `slow` identifie les builds/GUI opt-in. Les dépréciations échouent les tests.
- Les tests unittest hérités de tufup restent tels quels, pytest les exécute.
- CI : Ubuntu et Windows, Python 3.13 à 3.15 ; macOS sur les PR (`06`), non bloquant.
- Les audits Python et des deux lockfiles Rust sont dans le job de sécurité,
  qui bloque `CI result` (PR et releases). Aucun avis n'est ignoré. `07` les
  relance chaque lundi sur `main`.
- Les hooks exécutent les contrôles rapides, dont pyright et le format Rust ;
  les suites Python et Rust complètes restent dans la CI.

## Publication

`02-tag-sync.yml` valide le commit puis déclenche `03-publish.yml` depuis le
tag. `05-build-updater.yml` produit et vérifie les distributions natives.
`03` publie via OIDC et attestations PEP 740 avec l'environnement `pypi`, puis
appelle les docs. Sans bump, seule la documentation `unreleased` est déployée.
Les anciens scripts locaux de build/upload sont retirés ; le build local
reste `uv run poe build`. La reprise d'une publication approuvée passe par le
workflow `03` depuis le tag existant, jamais par un upload avec token local.
Voir [.github/workflows/README.md](.github/workflows/README.md).

---

## Conventions de code

| Règle                | Détail                                                   |
| -------------------- | -------------------------------------------------------- |
| **Style**            | ruff, line-length 88, quotes doubles, Python 3.13+       |
| **Visibilité**       | tout module public déclare `__all__`                     |
| **Modules internes** | préfixés `_`                                             |
| **Imports de types** | uniquement sous `TYPE_CHECKING`                          |
| **assert**           | interdit hors `tests/`                                   |
| **Commentaires**     | uniquement si le WHY est non évident                     |
| **Crédit**           | garder la mention de tufup dans les docstrings de module |

---

## Règles de comportement

### Avant toute modification

- Lire les fichiers concernés et le code tufup correspondant. Pas de
  suppositions sur l'API python-tuf : vérifier dans la version installée.
- Travailler sur l'issue du TODO et respecter son périmètre.

### Pendant les modifications

- Édits chirurgicaux, pas de refactor hors de l'issue en cours.
- Toute modification de `src/` → relancer `pytest` et `ruff check`.
- Aucun test ne doit dépendre du réseau : mocker les téléchargements.
- `tests/data/` est régénéré par l'exemple de workflow du dépôt, jamais
  édité à la main.

### Commits

Conventional Commits, en anglais (voir `CONTRIBUTING.md`) :
`type(scope): description en minuscules`. Scopes usuels : `client`, `repo`,
`cli`, `common`, `utils`, `deps`, `docs`, `ci`.

### Actions irréversibles

Demander confirmation avant : `git push --force`, publication PyPI,
suppression de fichiers, modification des workflows CI.

---

## Ce qu'il ne faut pas faire

- Committer une clé privée hors du keystore de test (`tests/data/keystore`).
- Réintroduire `securesystemslib.interface`, `SSlibSigner` ou `requests`
  après leur retrait.
- Changer les identifiants de clés d'un dépôt existant.
- Ajouter des dépendances à `dependencies` sans discussion préalable.
- Publier sur PyPI sans validation CI complète.
