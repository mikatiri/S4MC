import os
from collections.abc import Generator
from pathlib import Path

import pytest
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from application.project_asset_service import (
    MAX_ICON_FILE_BYTES,
    ProjectAssetError,
    ProjectAssetService,
)
from application.project_service import ProjectService, TraitService
from domain.elements import Trait
from storage.project_repository import ProjectRepository


@pytest.fixture(scope="module")
def qt_app() -> Generator[QApplication, None, None]:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    application = QApplication.instance() or QApplication([])
    yield application


def _image_bytes(width: int = 24, height: int = 24, color: int = 0xFF336699) -> bytes:
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(color)
    buffer = QBuffer()
    assert buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    assert image.save(buffer, "PNG")
    return bytes(buffer.data())


def _saved_project(tmp_path: Path):
    repository = ProjectRepository()
    path = tmp_path / "source" / "project.json"
    project = repository.create(path, "Portable")
    return repository, path, project


def test_image_is_validated_copied_with_relative_path_and_survives_reopen(
    tmp_path: Path,
    qt_app: QApplication,
) -> None:
    del qt_app
    repository, project_path, project = _saved_project(tmp_path)
    source = tmp_path / "source-image.png"
    source.write_bytes(_image_bytes())
    asset_service = ProjectAssetService()
    relative_path = asset_service.import_trait_icon(project_path, source)
    project, trait = TraitService().add_trait(project)
    trait = Trait.model_validate({**trait.model_dump(), "icon_path": relative_path})
    project = TraitService().update_trait(project, trait)

    repository.save(project_path, project)
    reopened = repository.open(project_path)
    saved_trait = reopened.elements[0]

    assert isinstance(saved_trait, Trait)
    assert saved_trait.icon_path == relative_path
    assert not Path(relative_path).is_absolute()
    assert asset_service.resolve_icon_path(project_path, relative_path).read_bytes() == (
        source.read_bytes()
    )
    assert source.exists()
    assert (project_path.parent / relative_path).is_file()


def test_repeat_and_same_name_different_content_use_safe_distinct_paths(
    tmp_path: Path,
    qt_app: QApplication,
) -> None:
    del qt_app
    _repository, project_path, _project = _saved_project(tmp_path)
    first = tmp_path / "same.png"
    second = tmp_path / "other" / "same.png"
    second.parent.mkdir()
    first.write_bytes(_image_bytes(color=0xFF112233))
    second.write_bytes(_image_bytes(color=0xFF445566))
    service = ProjectAssetService()

    first_path = service.import_trait_icon(project_path, first)
    first_again = service.import_trait_icon(project_path, first)
    second_path = service.import_trait_icon(project_path, second)

    assert first_path == first_again
    assert first_path != second_path
    assert len(list((project_path.parent / "assets" / "icons").iterdir())) == 2
    assert first.read_bytes() != second.read_bytes()


@pytest.mark.parametrize(
    ("name", "content", "message"),
    [
        ("corrupt.png", b"not a raster image", "damaged"),
        ("wrong.txt", b"plain text", "damaged"),
    ],
)
def test_damaged_and_unsupported_image_files_are_rejected(
    tmp_path: Path,
    qt_app: QApplication,
    name: str,
    content: bytes,
    message: str,
) -> None:
    del qt_app
    _repository, project_path, _project = _saved_project(tmp_path)
    source = tmp_path / name
    source.write_bytes(content)

    with pytest.raises(ProjectAssetError, match=message):
        ProjectAssetService().import_trait_icon(project_path, source)


def test_file_size_dimensions_and_aspect_ratio_have_technical_bounds(
    tmp_path: Path,
    qt_app: QApplication,
) -> None:
    del qt_app
    _repository, project_path, _project = _saved_project(tmp_path)
    service = ProjectAssetService()
    too_large = tmp_path / "too-large.png"
    too_large.write_bytes(b"\x00" * (MAX_ICON_FILE_BYTES + 1))
    wide = tmp_path / "wide.png"
    wide.write_bytes(_image_bytes(8193, 1))
    extreme_aspect = tmp_path / "extreme-aspect.png"
    extreme_aspect.write_bytes(_image_bytes(8192, 1))

    with pytest.raises(ProjectAssetError, match="16 MiB"):
        service.import_trait_icon(project_path, too_large)
    with pytest.raises(ProjectAssetError, match="technical safety limits"):
        service.import_trait_icon(project_path, wide)
    with pytest.raises(ProjectAssetError, match="aspect ratio"):
        service.import_trait_icon(project_path, extreme_aspect)


def test_project_relative_asset_paths_cannot_escape_the_project(
    tmp_path: Path,
) -> None:
    _repository, project_path, _project = _saved_project(tmp_path)

    with pytest.raises(ProjectAssetError, match="escapes"):
        ProjectAssetService().resolve_icon_path(project_path, "../outside.png")


def test_image_import_rejects_symlinked_asset_directories(
    tmp_path: Path,
    qt_app: QApplication,
) -> None:
    del qt_app
    _repository, project_path, _project = _saved_project(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (project_path.parent / "assets").symlink_to(outside, target_is_directory=True)
    source = tmp_path / "icon.png"
    source.write_bytes(_image_bytes())

    with pytest.raises(ProjectAssetError, match="symbolic link"):
        ProjectAssetService().import_trait_icon(project_path, source)

    assert list(outside.iterdir()) == []


def test_save_as_copies_only_referenced_assets_and_preserves_relative_paths(
    tmp_path: Path,
    qt_app: QApplication,
) -> None:
    del qt_app
    repository = ProjectRepository()
    service = ProjectService(repository)
    source_path = tmp_path / "original" / "project.json"
    project = service.create_project(source_path, "Project")
    image = tmp_path / "selected.png"
    image.write_bytes(_image_bytes())
    relative_path = ProjectAssetService().import_trait_icon(source_path, image)
    project, trait = TraitService().add_trait(project)
    trait = Trait.model_validate({**trait.model_dump(), "icon_path": relative_path})
    project = TraitService().update_trait(project, trait)
    service.save_project(source_path, project)
    target_path = tmp_path / "copied" / "project.json"

    service.save_project(target_path, project, source_path=source_path)

    reopened = service.open_project(target_path)
    saved_trait = reopened.elements[0]
    assert isinstance(saved_trait, Trait)
    assert saved_trait.icon_path == relative_path
    assert ProjectAssetService().resolve_icon_path(
        target_path, relative_path
    ).read_bytes() == image.read_bytes()
    assert (source_path.parent / relative_path).is_file()
