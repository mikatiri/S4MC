# Журнал работ — импорт и просмотр каталога иконок

- **Дата:** 20 декабря 2026
- **Этап:** локальный импорт каталога Sims 4 Studio HTML.
- **Проверенная платформа:** macOS ARM64, Python 3.12.10, PySide6.
- **Внешний источник:** `/Users/viktoriakalizanova/Documents/iconsSims4.html`.
  Файл прочитан, не изменен и не скопирован в репозиторий.

## Наблюдаемая структура HTML

- Каждая карточка представлена `div.icon-item`.
- Имя находится в `span` внутри `div.icon-name`.
- Игровой набор дан отдельным `div.pack-icon`: pack identifier находится в
  классе, отображаемое название — в `title`.
- TGI записан в текстовом содержимом карточки как три hex-поля через `:`.
  Между чтениями файла текст может разрезаться; parser собирает все фрагменты
  карточки до извлечения ключа.
- PNG хранится в `img src="data:image/png;base64,..."`. Импорт принимает только
  встроенный PNG data URL; внешние URL и прочие форматы не загружаются.
- Текст карточки содержит формат исходной игровой текстуры, source resolution и
  optional mip metadata (`No Mips` или `MipMaps:8`). Встречаются DST5,
  Uncompressed и DST1.
- Названия слот-метаданных (`icon`, `pie_menu_icon`,
  `instance_display_icon`) optional. Parser исключает текст имени из поиска
  этих labels, чтобы имя с подстрокой `icon` не создавало фиктивный slot.

## Результат полного импорта

- Размер HTML: **104,858,447 bytes**; SHA-256:
  `ac59d7bd07272da1320d00c173e0ce85ba9f6831ccc1ecb072da4c6c26431542`.
- Обнаружено **12,878** карточек и уникальных TGI; **12,878** встроенных PNG;
  **37** pack identifiers; пропусков при импорте не было.
- Исходные текстурные форматы: DST5 — 9,709; Uncompressed — 3,017; DST1 — 152.
  Зафиксировано 151 различное source-разрешение.
- Первый импорт: **32.43 s**, SQLite-файл — 8,679,424 bytes, image + thumbnail
  cache — **147,311,477 bytes**.
- Повторный импорт той же канонической source path: 0 новых записей,
  **12,878 обновлений**, дубликаты не появились.
- Процесс полного integration pytest, включавший два импорта, занял 55.70 s.
  `/usr/bin/time -l` сообщил maximum resident set size **179,027,968 bytes**
  (≈171 MiB) и peak memory footprint **87,050,432 bytes** (≈83 MiB).
  Это process-level показатели pytest/Qt на macOS, не только parser heap.

## Реализация

```text
application/
  icon_html_importer.py       bounded HTML preflight and streaming card parser
  icon_catalog_service.py     PNG validation, thumbnails, import/search use cases
domain/
  icon_catalog.py             typed local records and import summary
storage/
  icon_catalog_repository.py  SQLite schema, TGI persistence, bounded cache
presentation/
  icon_browser.py             paginated search/filter/preview/confirmation dialog
  icon_import_worker.py       Qt worker for non-blocking imports
  main_window.py              Tools menu actions and local-service wiring
tests/
  test_icon_catalog.py        synthetic parser/storage/browser/worker tests
  test_icon_catalog_integration.py opt-in external full-file integration test
```

SQLite и изображения хранятся отдельно от переносимых project JSON. Instance
сохраняется как 16-значный hex TEXT, поэтому все 64 бита точны и не зависят от
signed SQLite INTEGER. SQLite cache ограничен 512 MiB; исходное изображение —
16 MiB, размеры — не более 8192 по стороне и 16,777,216 пикселей. Страницы
браузера содержат до 60 результатов, миниатюры запрашиваются для отображаемой
страницы. HTML не исполняется, сеть не используется.

Выбор в браузере возвращает отдельную catalog record и показывает ее TGI, но
не меняет Trait и не считается подтверждением допустимости игровых Trait
настроек. Изображения и пользовательский HTML не добавлялись в Git.

## Проверки и ограничения

- Полный suite: **63 passed, 1 skipped**. Пропущен только opt-in integration
  test без переменной `S4MC_ICON_CATALOG_HTML`; с внешним fixture он прошел:
  **1 passed**.
- Ruff для всех измененных Python-модулей и тестов: **All checks passed**.
- `git diff --check`: без замечаний.
- Qt browser и background import worker проверены offscreen; ручной запуск
  отдельного видимого desktop окна в этой записи не подтверждается.
- Windows не тестировалась. Нет Trait Editor binding, XML/STBL generation,
  PACKAGE export, автоматической проверки игровых tuning-связей или гарантии,
  что будущие варианты HTML используют ту же разметку.

Статусы обновлены в [README](../README.md), [архитектуре](../docs/ARCHITECTURE.md)
и [roadmap](../docs/DEVELOPMENT_ROADMAP.md).
