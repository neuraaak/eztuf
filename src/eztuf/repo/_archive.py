"""Repository internals, ported from tufup 0.9.0 (MIT, Dennis)."""

import logging
import pathlib
import tarfile

# Third-party imports
# Local imports
from eztuf.common import TargetMeta

logger = logging.getLogger(__name__)


def make_gztar_archive(
    src_dir: pathlib.Path | str,
    dst_dir: pathlib.Path | str,
    app_name: str,
    version: str,
    tar_format: int = tarfile.PAX_FORMAT,
) -> TargetMeta:
    """
    Create a gzipped tar archive in the dst_dir, based on content of src_dir.

    The PAX_FORMAT is currently the default tar format [1] used by the tarfile
    module. For improved portability [2] and reproducibility [3], this can be changed
    e.g. to USTAR_FORMAT.

    [1]: https://www.gnu.org/software/tar/manual/html_node/Formats.html#Formats
    [2]: https://www.gnu.org/software/tar/manual/html_node/Portability.html#Portability
    [3]: https://www.gnu.org/software/tar/manual/html_node/Reproducibility.html#Reproducibility
    """
    # ensure paths
    src_dir = pathlib.Path(src_dir)
    dst_dir = pathlib.Path(dst_dir)
    # compose archive path and check existence
    archive_filename = TargetMeta.compose_filename(
        name=app_name, version=version, is_archive=True
    )
    archive_path = dst_dir / archive_filename
    if (
        archive_path.exists()
        and input(f"Found existing archive: {archive_path}.\nOverwrite? [n]/y") != "y"
    ):
        print("Using existing archive.")
        return TargetMeta(archive_path)
    # Make gzipped tar archive. Note that TarFile.add() sorts members by filename, see:
    # https://github.com/python/cpython/blob/64c9fcc8930f927f5fa903b9d6d442af85a101d1/Lib/tarfile.py#L2162
    with tarfile.open(archive_path, mode="w:gz", format=tar_format) as tar:
        # the filter arg could be used in future versions to modify the tarinfo objects
        tar.add(name=src_dir, arcname=".", recursive=True, filter=None)
    return TargetMeta(target_path=archive_path)
