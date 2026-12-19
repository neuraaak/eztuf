# ///////////////////////////////////////////////////////////////
# CHECK_YAML - Pre-commit hook: YAML syntax validator
# Project: eztuf
# ///////////////////////////////////////////////////////////////

"""Pre-commit hook: validate YAML syntax."""

# ///////////////////////////////////////////////////////////////
# IMPORTS
# ///////////////////////////////////////////////////////////////
# Standard library
import sys
from pathlib import Path

# Third-party
import yaml

# ///////////////////////////////////////////////////////////////

rc = 0
for path in sys.argv[1:]:
    try:
        with Path(path).open(encoding="utf-8") as f:
            # yaml.Loader mirrors the --unsafe flag of pre-commit-hooks check-yaml,
            # required for MkDocs !!python/name: tags.
            yaml.load(f, Loader=yaml.Loader)  # noqa: S506
    except yaml.YAMLError as exc:
        print(f"{path}: {exc}")
        rc = 1
    except OSError as exc:
        print(f"{path}: {exc}")
        rc = 1

sys.exit(rc)
