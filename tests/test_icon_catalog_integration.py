import os
from pathlib import Path

import pytest

from application.icon_catalog_service import IconCatalogService
from storage.icon_catalog_repository import IconCatalogRepository

USER_CATALOG_PATH = os.environ.get("S4MC_ICON_CATALOG_HTML")


@pytest.mark.integration
@pytest.mark.skipif(
    not USER_CATALOG_PATH,
    reason="Set S4MC_ICON_CATALOG_HTML to an external Sims 4 Studio HTML catalog",
)
def test_full_user_catalog_import_and_repeat_update(tmp_path: Path) -> None:
    source_path = Path(USER_CATALOG_PATH or "").expanduser()
    assert source_path.is_file(), f"Catalog does not exist: {source_path}"
    repository = IconCatalogRepository(
        tmp_path / "catalog.sqlite3",
        tmp_path / "icon-cache",
    )
    service = IconCatalogService(repository)

    first = service.import_html(source_path)
    second = service.import_html(source_path)

    print(
        f"source_bytes={first.source_bytes} cards={first.cards_seen} "
        f"inserted={first.records_inserted} skipped={first.records_skipped} "
        f"elapsed_seconds={first.elapsed_seconds:.2f} "
        f"cache_bytes={repository.cache_usage_bytes()}"
    )
    assert first.cards_seen == 12_878
    assert first.records_inserted == 12_878
    assert first.records_skipped == 0
    assert second.records_inserted == 0
    assert second.records_updated == 12_878
    assert len(service.list_packs()) == 37
