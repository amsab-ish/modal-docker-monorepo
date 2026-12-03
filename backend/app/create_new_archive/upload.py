import shutil
import tempfile
import uuid
from pathlib import Path, PureWindowsPath
from urllib.parse import unquote

from starlette.datastructures import UploadFile


def save_archive_upload(root: Path, files: list[UploadFile]) -> Path:
    """Write all files before making the archive directory available for ingestion."""
    archive_path = root / f"upload-{uuid.uuid4().hex}"
    with tempfile.TemporaryDirectory(prefix=".modal-upload-", dir=root) as staging:
        staging_path = Path(staging)
        try:
            for upload in files:
                relative_path = unquote(upload.filename or "", errors="strict")
                parts = relative_path.split("/")
                if (
                    len(str(archive_path)) + 1 + len(relative_path) > 2000
                    or any(
                        part in ("", ".", "..")
                        or "\\" in part
                        or "\x00" in part
                        or PureWindowsPath(part).drive
                        or len(part.encode("utf-8")) > 255
                        for part in parts
                    )
                ):
                    raise ValueError("Een bestand heeft een ongeldig mappad.")

                target = staging_path.joinpath(*parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.is_dir():
                    raise IsADirectoryError(target)
                with target.open("xb") as destination:
                    shutil.copyfileobj(upload.file, destination)
        except (FileExistsError, IsADirectoryError, NotADirectoryError) as error:
            raise ValueError("De selectie bevat dubbele of conflicterende bestandspaden.") from error

        staging_path.chmod(0o755)
        staging_path.rename(archive_path)
    return archive_path
