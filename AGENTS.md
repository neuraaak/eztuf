# AGENTS.md — eztuf

Fichier de référence autonome pour les agents IA travaillant sur ce repo.
Lire entièrement avant toute modification.

---

## Identité du projet

| Champ           | Valeur                                                                                          |
| --------------- | ----------------------------------------------------------------------------------------------- |
| **Nom**         | eztuf                                                                                           |
| **Version**     | 0.1.0 (première version fonctionnelle : portage de tufup vers python-tuf 7)                     |
| **Python**      | ≥ 3.13                                                                                          |
| **Licence**     | MIT (notice d'origine de tufup conservée dans `LICENSE`)                                        |
| **Description** | Mises à jour automatiques d'applications sur python-tuf. Fork de tufup porté vers python-tuf 7. |
| **Upstream**    | <https://github.com/dennisvang/tufup> (0.9.0, python-tuf 4.0)                                   |
| **PyPI**        | <https://pypi.org/project/eztuf/>                                                               |
| **Repo**        | <https://github.com/neuraaak/eztuf>                                                             |
| **Docs**        | <https://neuraaak.github.io/eztuf/>                                                             |

---

## État : portage de tufup en cours

Le code de tufup 0.9.0 est importé (#4), tourne sur python-tuf 7 (#7) et passe
`poe check` sans exception héritée (#10). La feuille de route est dans
[TODO.md](TODO.md) et le jalon
[tufup port](https://github.com/neuraaak/eztuf/milestone/1). Une issue = une
PR, dans l'ordre du TODO.

Stratégie :

1. **Base** (#4) : tufup 0.9.0 importé tel quel, renommé `tufup` → `eztuf`,
   toujours sur python-tuf 4. La suite de tests doit passer avant toute autre
   modification.
2. **Clés** (#5, #6) : API `Signer` de securesystemslib, encore compatible
   0.31, puis migration des clés tufup.
3. **python-tuf 7** (#7, #8, #9) : montée de version, `Updater(bootstrap=…)`,
   fetcher urllib3.
4. **Standards** (#10) : typage 3.13, `poe check` propre, suppression des
   contournements obsolètes.

Ne pas mélanger ces étapes dans une même PR : chaque diff doit rester lisible
face au code de tufup.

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

## Architecture cible

Elle reprend les modules de tufup :

```text
src/eztuf/
├── __init__.py             # API publique (__all__), point d'entrée CLI
├── __main__.py             # python -m eztuf
├── _version.py
├── common.py               # TargetMeta, Patcher, BinaryDiff
├── client.py               # Client (sous-classe de tuf.ngclient.Updater), fetcher
├── repo/
│   ├── __init__.py         # Repository, Keys, Roles
│   ├── migrate.py          # migration des clés tufup (eztuf migrate-keys)
│   └── _cli.py             # commande eztuf (argparse), interne
└── _utils/                 # interne
    ├── __init__.py         # saisies interactives, log_print
    └── platform_specific.py  # install_update Windows / macOS / Linux
```

Couches vérifiées par import-linter (`poe imports`, contrats dans
`pyproject.toml`), flux descendant : `client` | `repo` (indépendants) →
`common` → `_utils` ; dans `repo`, `_cli` → `migrate`.

Les modules publics déclarent `__all__` ; les modules internes sont préfixés
par `_` et ne font pas partie de l'API.

---

## Commandes de validation

```bash
uv sync --locked --group dev
uv run poe check        # format-check + lint + typecheck + test
uv run poe lint-fix     # corrige automatiquement
uv run poe test-unit    # tests unitaires seuls
uv run poe security     # bandit + pip-audit
uv run poe docs-build   # build Zensical en mode strict
```

- Coverage ≥ 70 % obligatoire (`fail_under`).
- Markers pytest : `unit`, `integration`, `slow`.
- Les tests unittest hérités de tufup restent tels quels, pytest les exécute.
- CI : Ubuntu et Windows, Python 3.13 à 3.15 (macOS : #23, reporté).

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
