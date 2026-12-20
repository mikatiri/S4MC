# Журнал работ — минимальное настольное приложение S4MC

- **Дата:** 20 декабря 2026
- **Область:** минимальное рабочее приложение, переносимая модель проекта, JSON storage и базовый PySide6 GUI.
- **Платформа проверки:** macOS 26.3, ARM64; Python 3.12.10.
- **Ограничения соблюдены:** игровые модели Trait/Buff, редакторы, PACKAGE export, S4TK integration и генератор Resource ID не добавлялись. Исследовательский S4TK runner и существующий STBL codec не изменялись. Game files и пользовательские Mods не затрагивались.

## Созданная структура

```text
app/
  main.py                         CLI/application entry point
application/
  project_service.py              create/open/save use cases
domain/
  project.py                      Pydantic Project model, schema v1
presentation/
  main_window.py                  PySide6 main window and project workflows
storage/
  project_repository.py            JSON repository, migration hook, backups
tests/
  test_main_window.py
  test_project.py
  test_project_repository.py
```

Также добавлены `pyproject.toml`, `.gitignore` и macOS setup/run instructions в `README.md`.

## Реализовано

- `Project` содержит schema version, UUID project ID, name, description, timezone-aware `created_at`/`updated_at` и пустой по умолчанию `elements`. Неподтвержденные поля запрещены; имя не может быть пустым или превышать 120 символов.
- `ProjectRepository` создает, открывает и сохраняет JSON. Ошибки чтения, поврежденный JSON, неверная модель и неподдерживаемая schema version сообщаются отдельными ошибками.
- Предусмотрен migration hook с переходом по одной schema version за раз; проверен на синтетическом migration fixture. Реальных старых файлов проекта пока нет.
- Сохранение пишет временный файл рядом с целевым, flush/fsync-ит и использует `os.replace`. Перед повторной записью предыдущая версия атомарно копируется в `.s4mc/backups/`.
- `ProjectService` отделяет сценарии приложения от persistence; GUI не выполняет прямой JSON I/O.
- Главное окно имеет меню, навигацию, центральную область, свойства проекта и нижнюю панель состояния. Реализованы New/Open/Save/Save As, стартовый экран, имя/dirty state и защита от случайного сброса несохраненных правок.
- Запуск: `python -m app.main`; можно передать путь к существующему `project.json`.

## Проверки

- Установка `pip install -e ".[dev]"` завершилась успешно. Фактически установлены PySide6 6.12.1 / Qt 6.12.1 и Pydantic 2.14.4.
- `.venv/bin/python -m pytest -q`: **25 passed** (14 тестов приложения/модели/storage/GUI и 11 существующих STBL tests).
- Ruff для новых модулей и новых тестов: **All checks passed**.
- Полный `ruff check .` сообщает об одном pre-existing import-order замечании `I001` в `sims4/strings/stbl.py`. Этот модуль сознательно не изменялся; новые файлы проходят и обычный, и явный `E,F` lint.
- Запущен настоящий `app.main` с `QT_QPA_PLATFORM=offscreen`; главное окно стало visible и приложение корректно завершилось через Qt event loop.
- GUI integration test прошел New → edit → Save → Open; repository tests отдельно проверили сохранение и повторное открытие, поврежденный JSON, несовместимую версию, миграционный hook, атомарность при ошибке replace и backup предыдущей версии.

## Границы и оставшиеся проверки

- Подтверждено только на macOS ARM64. Windows не запускалась и совместимость не объявляется подтвержденной; Windows остается обязательным gate на near-final версии.
- Проверка GUI выполнена на offscreen Qt, не ручной приемкой на нескольких разрешениях/дисплеях. `.app` packaging/signing не создавались.
- Schema migration API есть, но нет реальной предыдущей версии проекта для backward-compatibility проверки.
- Нет Trait/Buff models/editors, Resource Key workflows, SQLite local index, игровых adapters или PACKAGE export — это вне задачи и остается на следующих gates.
- Существующие 11 STBL tests прошли без изменений.

Документация статуса синхронизирована в [roadmap](../docs/DEVELOPMENT_ROADMAP.md), [architecture](../docs/ARCHITECTURE.md) и [technical research](../docs/TECHNICAL_RESEARCH.md).
