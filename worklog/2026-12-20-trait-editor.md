# Журнал работ — Trait domain model и редактор

> Историческая запись о первом Trait Editor. Сохранена без переписывания;
> описание внешних icon paths и первоначального save flow устарело и
> актуализировано в [журнале Trait UX/assets](./2026-12-20-trait-ux-assets.md).

- **Дата:** 20 декабря 2026
- **Этап:** первый typed game-element authoring flow.
- **Проверенная платформа:** macOS ARM64, Python 3.12.10.
- **Исследовательские источники:** локальный игровой Trait `trait_Savant` и его STBL/Combined Tuning записи, описанные в [TECHNICAL_RESEARCH.md](../docs/TECHNICAL_RESEARCH.md) и [журнале локального исследования](./2026-12-20-local-game-format-study.md); структура Mod Constructor 5, описанная в [журнале технической проверки](./2026-12-20-technical-validation.md).

## Подтвержденный scope модели

- Внутренний ID элемента S4MC — отдельный UUID, не игровой Instance ID.
- `internal_name` хранит авторское имя. Локальный пример `trait_Savant` подтверждает наличие такого имени, но не универсальные ограничения/генерацию.
- Авторские `name` и `description` отделены от дополнительной карты локализованных строк.
- Для проверенного Trait STBL labels названы `display_name` и `trait_description`; это не универсальный контракт для всех типов Trait. STBL key generation не выполняется.
- `GameResourceKey` хранится отдельно и содержит uint32 `type`, uint32 `group`, uint64 `instance`. По умолчанию ключ отсутствует; ID generator и hash/salt rules не добавлялись.
- `icon_path` — необязательная внешняя ссылка. При выборе `QImageReader` проверяет, что файл существует и читаем; приложение не копирует его в проект. Перемещение файла может разорвать ссылку.
- Самостоятельные Trait gameplay/tuning fields исследованными примерами не подтверждены. `TraitTuning` намеренно пустой. Наблюдавшийся `buffs[].buff_type` — связь Trait→Buff, а не standalone setting; в редактор не добавлялся.
- Trait/Buff relationship model, XML/STBL generation, PACKAGE export и S4TK не добавлялись.

## Созданная структура

```text
domain/
  elements.py                    Trait, localization, optional TGI, empty tuning,
                                 preserved legacy element
  project.py                     Project schema v2 and unique element IDs
application/
  project_service.py             project details plus Trait add/update/delete use cases
storage/
  project_migrations.py          explicit schema v1 → v2 migration
  project_repository.py          typed migration errors and legacy preservation
presentation/
  main_window.py                 Add Element → Trait, element list and dirty-state flow
  trait_editor.py                General, Localization, Icon, Resource Key and Tuning
tests/
  test_trait.py
  test_main_window.py            create/edit/switch/save/reopen/delete and icon flows
```

Schema v1 unknown element dictionaries are wrapped in a typed legacy carrier instead of being dropped or interpreted as Trait. Their nested data is preserved. Trait UUID uniqueness is validated across all elements in a Project.

## Проверки

- Полный pytest suite: **51 passed**.
- Ruff на измененных source/test modules: **All checks passed**.
- `git diff --check`: без замечаний.
- Qt integration tests выполняют реальный `MainWindow`/`TraitEditor` event flow: add → edit → localize → switch → save → reopen; также deletion confirmation, unsaved close save, image validation/reference, schema migration и legacy preservation.
- GUI integration выполнен на macOS ARM64 через offscreen Qt. Ручная интерактивная проверка отдельного видимого desktop window в этой записи не подтверждается.

## Ограничения

- Windows и сборка `.app` не тестировались; Windows остается обязательным near-final gate.
- Иконка остается внешним абсолютным путем и не переносится вместе с проектом.
- Tuning, игровые Resource Keys, localization keys, XML, STBL и PACKAGE export не генерируются.
- Buff Editor и Trait→Buff relationships отложены до отдельного подтверждения полей/контракта.
- Не запускались Sims 4 и пользовательские Mods; игровые/пользовательские файлы не изменялись.

Статус отражен в [README](../README.md), [архитектуре](../docs/ARCHITECTURE.md) и [roadmap](../docs/DEVELOPMENT_ROADMAP.md).
