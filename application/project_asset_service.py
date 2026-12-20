"""Validated, portable image assets for project elements."""

import hashlib
import os
import tempfile
from pathlib import Path, PurePosixPath

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QImageReader

from domain.elements import Trait
from domain.project import Project

MAX_ICON_FILE_BYTES = 16 * 1024 * 1024
MAX_ICON_DIMENSION = 8192
MAX_ICON_PIXELS = 16_777_216
MAX_ICON_ASPECT_RATIO = 16
_FORMAT_SUFFIXES = {
    "bmp": "bmp",
    "gif": "gif",
    "jpeg": "jpg",
    "jpg": "jpg",
    "png": "png",
    "tif": "tif",
    "tiff": "tif",
    "webp": "webp",
}


class ProjectAssetError(Exception):
    """Raised when a project image asset is invalid or cannot be managed."""


class ProjectAssetService:
    def import_trait_icon(self, project_path: Path, source_path: Path) -> str:
        project_file = self._resolve_project_file(project_path)
        source = Path(source_path).expanduser()
        try:
            source = source.resolve(strict=True)
            if not source.is_file():
                raise ProjectAssetError("The selected image is not a regular file")
            with source.open("rb") as stream:
                image_data = stream.read(MAX_ICON_FILE_BYTES + 1)
        except OSError as error:
            raise ProjectAssetError(f"Could not read the selected image: {error}") from error

        if not image_data:
            raise ProjectAssetError("The selected image file is empty")
        if len(image_data) > MAX_ICON_FILE_BYTES:
            raise ProjectAssetError(
                f"Image files must be no larger than {MAX_ICON_FILE_BYTES // (1024 * 1024)} MiB"
            )

        image_format = self._validate_image(image_data)
        digest = hashlib.sha256(image_data).hexdigest()
        relative_path = f"assets/icons/{digest}.{_FORMAT_SUFFIXES[image_format]}"
        destination = project_file.parent / relative_path
        self._write_content_addressed_file(
            destination,
            image_data,
            project_file.parent,
        )
        return relative_path

    def resolve_icon_path(self, project_path: Path, icon_path: str) -> Path:
        path = Path(icon_path)
        if path.is_absolute():
            return path
        project_root = self._resolve_project_file(project_path).parent
        try:
            resolved = (project_root / path).resolve(strict=False)
            resolved.relative_to(project_root.resolve())
        except (OSError, ValueError) as error:
            raise ProjectAssetError(
                "The project-relative image path escapes the project folder"
            ) from error
        return resolved

    def copy_referenced_assets(
        self,
        source_project_path: Path,
        target_project_path: Path,
        project: Project,
    ) -> None:
        self._resolve_project_file(source_project_path)
        target_file = Path(target_project_path).expanduser()
        try:
            target_file.parent.mkdir(parents=True, exist_ok=True)
            target_root = target_file.parent.resolve(strict=True)
        except OSError as error:
            raise ProjectAssetError(
                f"Could not prepare target project folder: {error}"
            ) from error
        for element in project.elements:
            if not isinstance(element, Trait) or element.icon_path is None:
                continue
            relative = PurePosixPath(element.icon_path)
            if relative.is_absolute():
                continue
            if (
                relative.parts[:2] != ("assets", "icons")
                or "\\" in element.icon_path
                or ".." in relative.parts
            ):
                raise ProjectAssetError(
                    f"Unsupported relative project image path: {element.icon_path}"
                )
            source = self.resolve_icon_path(source_project_path, element.icon_path)
            if not source.is_file():
                raise ProjectAssetError(
                    f"Referenced project image is missing: {element.icon_path}"
                )
            try:
                with source.open("rb") as stream:
                    image_data = stream.read(MAX_ICON_FILE_BYTES + 1)
            except OSError as error:
                raise ProjectAssetError(
                    f"Could not copy project image '{element.icon_path}': {error}"
                ) from error
            if len(image_data) > MAX_ICON_FILE_BYTES:
                raise ProjectAssetError(
                    f"Referenced project image exceeds the size limit: {element.icon_path}"
                )
            digest = hashlib.sha256(image_data).hexdigest()
            if relative.stem != digest:
                raise ProjectAssetError(
                    f"Referenced project image failed its content check: {element.icon_path}"
                )
            destination = target_root.joinpath(*relative.parts)
            self._write_content_addressed_file(
                destination,
                image_data,
                target_root,
            )

    @staticmethod
    def _resolve_project_file(project_path: Path) -> Path:
        project_file = Path(project_path).expanduser()
        try:
            resolved = project_file.resolve(strict=True)
        except OSError as error:
            raise ProjectAssetError(
                f"Could not locate the project file '{project_file}': {error}"
            ) from error
        if not resolved.is_file():
            raise ProjectAssetError(
                f"Project file does not exist: {resolved}"
            )
        return resolved

    @staticmethod
    def _validate_image(image_data: bytes) -> str:
        buffer = QBuffer()
        buffer.setData(image_data)
        if not buffer.open(QIODevice.OpenModeFlag.ReadOnly):
            raise ProjectAssetError("Could not inspect the selected image")
        try:
            reader = QImageReader(buffer)
            reader.setAutoTransform(True)
            if not reader.canRead():
                raise ProjectAssetError(
                    "The selected file is damaged or is not a supported raster image"
                )
            image_format = (
                bytes(reader.format()).decode("ascii", errors="ignore").lower()
            )
            if image_format not in _FORMAT_SUFFIXES:
                raise ProjectAssetError(
                    f"Image format '{image_format or 'unknown'}' is not supported"
                )

            dimensions = reader.size()
            ProjectAssetService._validate_dimensions(
                dimensions.width(), dimensions.height()
            )
            image = reader.read()
        finally:
            buffer.close()
        if image.isNull():
            raise ProjectAssetError(
                f"The {image_format.upper()} image could not be decoded"
            )
        width, height = image.width(), image.height()
        ProjectAssetService._validate_dimensions(width, height)
        return image_format

    @staticmethod
    def _validate_dimensions(width: int, height: int) -> None:
        if (
            width <= 0
            or height <= 0
            or width > MAX_ICON_DIMENSION
            or height > MAX_ICON_DIMENSION
            or width * height > MAX_ICON_PIXELS
        ):
            raise ProjectAssetError(
                "Image dimensions exceed the technical safety limits "
                f"({MAX_ICON_DIMENSION} px per side and "
                f"{MAX_ICON_PIXELS:,} pixels total)"
            )
        ratio = max(width, height) / min(width, height)
        if ratio > MAX_ICON_ASPECT_RATIO:
            raise ProjectAssetError(
                "Image aspect ratio exceeds the technical limit "
                f"of {MAX_ICON_ASPECT_RATIO}:1"
            )

    @staticmethod
    def _write_content_addressed_file(
        destination: Path,
        content: bytes,
        project_root: Path,
    ) -> None:
        try:
            root = project_root.resolve(strict=True)
            relative_parent = destination.parent.relative_to(root)
        except (OSError, ValueError) as error:
            raise ProjectAssetError(
                "Project image destination is outside the project folder"
            ) from error
        current = root
        try:
            for component in relative_parent.parts:
                current = current / component
                if current.is_symlink():
                    raise ProjectAssetError(
                        f"Project image directory is a symbolic link: {current}"
                    )
                current.mkdir(exist_ok=True)
                if not current.is_dir():
                    raise ProjectAssetError(
                        f"Project image directory is not a directory: {current}"
                    )
        except OSError as error:
            raise ProjectAssetError(
                f"Could not prepare project image directory: {error}"
            ) from error
        if destination.is_symlink():
            raise ProjectAssetError(
                f"Project image destination is a symbolic link: {destination}"
            )
        if destination.exists() and not destination.is_file():
            raise ProjectAssetError(
                f"Project image destination is not a regular file: {destination}"
            )

        temporary_path: Path | None = None
        try:
            if (
                destination.is_file()
                and destination.stat().st_size == len(content)
                and destination.read_bytes() == content
            ):
                return
            with tempfile.NamedTemporaryFile(
                dir=destination.parent,
                prefix=f".{destination.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)
                temporary_file.write(content)
                temporary_file.flush()
                os.fsync(temporary_file.fileno())
            os.replace(temporary_path, destination)
        except OSError as error:
            raise ProjectAssetError(
                f"Could not store project image '{destination}': {error}"
            ) from error
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
