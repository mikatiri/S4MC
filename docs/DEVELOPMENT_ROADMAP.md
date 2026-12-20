# План разработки MVP S4MC

Статус: project core, GUI workspace, Trait model/editor с раздельным Save Trait/Save Project, переносимыми пользовательскими иконками и отдельной Icon Catalog reference реализованы и проверены на macOS ARM64. Buff, игровые генераторы, DBPF/export и ID generator остаются незавершенными. Разработка — macOS-first; Windows остается обязательным gate на near-final/final версии.
Дата: 20 декабря 2026 года
Базовые документы: [исследование](./TECHNICAL_RESEARCH.md), [архитектура](./ARCHITECTURE.md)

Задачи намеренно малы и имеют критерий завершения. Технические ограничения по Resource Key, SimData, Combined Tuning и DBPF должны блокировать только код, который зависит от этих неподтвержденных форматов; они не блокируют переносимый project core, работу с локальными файлами проекта или базовый UI.

## Этап 1 — исследование игровых форматов

1. **Подтвердить локальный источник данных.** Получить путь к установленной игре и поддерживаемый game build; доступ только на чтение.
   - Готово: `GameVersion.txt` и `EP21/Version.ini` совпадают на `1.130.87.1220`; игровые файлы не изменялись.
2. **Собрать минимальный fixture set.** Выбрать по одному существующему Trait, Buff, соответствующим tuning/SimData и STBL.
   - Форматный пример выбран: `trait_Savant` → `Buff_Trait_Savant`, оба SimData и English/Russian STBL; TGI и package source описаны в исследовании. DLC/runtime dependency еще не проверена. Payload EA не сохраняется и не публикуется.
3. **Проверить понятие Resource Key.** Сопоставить тип/группу/instance и отображение в сторонних инструментах; отдельно проверить instance key generation и collisions.
   - Для выбранных ресурсов подтверждены ширины type/group/instance и вывод key из Combined Tuning. Проверены Mod Constructor/S4CL источники и candidate hashes на пяти сторонних mod PACKAGE; правила по type/high-bit расходятся. Генерация ID, salt/seed convention и collision handling остаются открытыми, генератор не реализовывать.
4. **Сравнить DBPF writers.** Проверить s4pi/s4pe, S4Py и подходящие альтернативы: чтение, запись, сжатие, unknown resource preservation, OS targets, лицензии.
   - S4TK models 0.6.14 прошел воспроизводимые round-trip на FullBuild, DeltaBuild и двух user-mod PACKAGE на macOS: TGI и проверенные raw/unknown payload сохранены, повторные outputs стабильны; выбраны ограниченные known-type probes. Delta DATA v`0x0101` после записи становится XML; повторный normalized DOM hash стабилен, но сохранение непредставленных полей/binary layout не доказано. Research runner теперь имеет DBPF preflight, resource budgets, единый input snapshot, canonical output path и worker timeout; clean `npm ci`, 20 security/regression tests и `npm audit` (0 findings) проверены на macOS. DBPF integration остается заблокирована отсутствием OS-level RSS isolation, Node/Python bridge, исчерпывающих known-codec/fuzz tests, license notice review и проверки в игре. Windows проверяется позднее, на near-final.
5. **Проверить STBL и XML round-trip.** Подтвердить STBL v5, Unicode, format tokens и Combined Tuning XML/DATA.
   - STBL payload reader/writer реализован; 11 tests покрывают Unicode/длину UTF-8, форматные токены, повторный round-trip, truncated/malformed headers, reserved bytes, внутреннее сжатие, `string_length` и count mismatch. Сериализация не менялась. Локальные English/Russian STBL проверены in-memory. FullBuild XML и DeltaBuild DATA одного TGI подтверждены; S4TK DATA→XML normalization наблюдалась, Delta patch precedence остается гипотезой.
6. **Отделить original game и user Mods.** Игровые ресурсы брать только из игровых PACKAGE; Mods использовать лишь как provenance-marked дополнительные примеры.
   - Инвентаризированы 1 904 `.package` и 88 `.ts4script`; содержимое TS4SCRIPT не читалось и не запускалось. Пять отдельных пользовательских PACKAGE использовались для агрегированного hash анализа, два — для round-trip; ни один mod payload не сохранялся в репозитории. Будущий анализ пользовательских PACKAGE должен быть отдельной функцией.

**Gate этапа 1:** выполнены локальные исследования, необходимые для формата-независимой части. Можно начинать Этап 2 на macOS. Нерешенные игровые форматы не разрешают писать соответствующие генераторы/export adapters, но не блокируют общее ядро. Windows не является gate-ом начала разработки.

## Этап 2 — минимальное переносимое ядро проекта (macOS-first)

1. **Готово:** `pyproject.toml`, Python `3.12`, PySide6/Pydantic, pytest и Ruff.
2. **Готово в текущем scope:** Pydantic `Project` с UUID, schema version 3, метаданными, UTC timestamps и typed `elements`; неподтвержденные игровые поля запрещены.
3. **Готово:** JSON create/open/save, явные ошибки для поврежденных/несовместимых файлов, последовательные schema migrations v1→v2→v3, atomic replace и backup прежней версии.
   - Migration тестируется на schema v1 payload с пустым проектом и неизвестным элементом; неизвестные поля сохраняются в legacy wrapper.
4. **Отложено до отдельного подтверждения:** Resource Key хранение и новые Instance ID. Генератор не реализовывать, пока алгоритмы не подтверждены.
5. **Отложено:** Trait/Buff связи и dangling-reference validation; Trait model не выдумывает связь по одному примеру `buff_type`.
6. **Готово для bootstrap:** тесты Project/element модели, валидации, JSON round-trip, поврежденного JSON, schema migration, atomic save/backup и legacy preservation.

**Gate минимального ядра пройден на macOS ARM64:** Python 3.12.10, Pydantic 2.14.4; полный suite после Trait этапа — 51 passed (включая STBL tests). Windows проверки отложены до near-final gate.

## Этап 3 — базовый GUI-каркас (macOS-first)

1. **Готово:** запуск `python -m app.main` и главное окно PySide6.
2. **Готово:** меню, навигационная панель, центральная рабочая область, панель свойств и нижняя панель сообщений.
3. **Готово:** GUI вызывает `ProjectService`; прямой JSON I/O в presentation отсутствует.
4. **Готово:** New спрашивает имя, предлагает `~/Documents/S4MC Projects` и позволяет выбрать другую директорию; создается отдельная папка с `project.json`, совпадающие имена не перезаписывают прежние проекты.
5. **Готово:** видимая Save button и стандартный Qt Save shortcut (`Cmd+S` на macOS, `Ctrl+S` на Windows); кнопка активна только при unsaved edits; close prompt предлагает Save/Discard/Cancel.
6. **Готово:** Projects/Elements переключают центральную область; Projects показывает метаданные и путь, Elements — реальные записи или пустое состояние.
7. **Проверено:** GUI workflows тестируются с offscreen Qt; реальный entry point показал видимое окно на macOS ARM64. Упаковка `.app` и Windows GUI пока не проверялись.

**Gate bootstrap проверен на macOS ARM64:** тесты покрывают выбор расположения, отдельную папку, открытие произвольного пути без изменения файла, Save/no-op state, close Save/Discard/Cancel, пустой проект и переключение страниц. Эти flows проходят в текущем полном suite; Python modules проходят Ruff. Обязательные Windows install/test/build/smoke остаются near-final gate перед выпуском.

## Этап 4 — редакторы элементов

1. **Готово:** typed Trait с внутренним UUID, authoring name/internal name/description, locale-code localization, project-relative user icon asset либо отдельным Icon Catalog reference, optional TGI и пустой `TraitTuning`.
2. **Готово:** Add Element → Trait, отдельный Trait Editor, редактирование/удаление с подтверждением, сохранение/повторное открытие и dirty-state.
   - Save Trait коммитит draft в модель проекта; Save Project/Save As сохраняет весь проект JSON. Черновики переживают переключение элементов; некорректный ввод блокирует Save и учитывается при закрытии.
   - Для user image выполняются технические проверки и копирование в `assets/icons/`; технические пределы не объявляются ограничениями игры. Старые абсолютные пути остаются для совместимости и отображаются как legacy references; при отсутствии файла UI показывает предупреждение.
   - Locale dropdown предлагает только локально подтвержденные примеры `en_US` и `ru_RU`; список явно неполный, старые неизвестные коды сохраняются.
   - Icon Catalog selection хранит отдельные TGI/provenance metadata, не копирует изображения и не назначает Trait Game Resource Key.
   - Ни один игровой Resource Key не генерируется; tuning UI сообщает об отсутствии независимо подтвержденных полей. `buff_type` пример не используется как Trait setting. Save Project не является PACKAGE export.
3. **Следующее, не начато:** Buff Editor на отдельно подтвержденных полях.
4. Добавить создание/удаление связей Trait ↔ Buff и переход к связанному объекту.
5. Реализовать XML editor с исходным текстом, предупреждениями об unknown content и запретом тихой перезаписи.
6. Реализовать STBL editor для verified localization format.

**Trait sub-gate расширен:** проверяются раздельные save boundaries, dirty/invalid drafts, Save/Discard/Cancel, relative image assets, Save As, catalog metadata, непроверенные locale values, project summary, selectable/copyable errors и компактный scrollable UI. Полный suite: **82 passed, 1 skipped** (внешний HTML fixture отсутствовал); Ruff проходит для всех измененных UI-файлов, общий lint имеет только прежний I001 в неизменённом STBL-модуле. Offscreen-проверка главного окна и native Cocoa mapping/dispatch Cmd+A/C/V проверены на macOS ARM64; ручной desktop acceptance не выполнялся. Подробности — в [журнале UX/assets](../worklog/2026-12-20-trait-ux-assets.md) и [follow-up журнале](../worklog/2026-12-20-trait-ux-follow-up.md). Buff/XML/STBL editors не реализованы. Windows verification выполняется на near-final версии.

## Этап — импорт каталога иконок (завершен)

1. **Формат проверен на пользовательском образце:** файл 104,858,447 bytes; 12,878 карточек `div.icon-item`, 12,878 уникальных TGI и встроенных PNG, 37 pack identifiers. Выявлены DST5 (9,709), Uncompressed (3,017), DST1 (152), 151 уникальное source-разрешение; metadata mip/slot optional и не везде присутствует.
2. Реализован потоковый parser и preflight: HTML ≤256 MiB, markup token ≤128 KiB, card text ≤64 KiB, ≤100,000 карточек; JavaScript не исполняется, внешние URL не загружаются.
3. Реализованы отдельные SQLite catalog и content-addressed PNG/thumbnail cache в app-data, с лимитом cache 512 MiB, per-image limit 16 MiB и размерными/pixel bounds. uint64 Instance хранится в точной 16-character hex форме.
4. Реализованы повторный import/upsert по source ID + TGI, поиск по имени/TGI, фильтр pack, постраничная выдача, превью/подробности/подтверждение выбора. GUI импорт запускается в Qt worker thread. Trait Editor может сохранить каталог TGI/metadata как отдельную reference без копирования image payload и без присвоения Trait Game Resource Key.
5. **Проверено полным импортом:** 12,878 записей добавлено, пропусков нет, 37 packs; повторный импорт — 0 новых / 12,878 обновлений. Время первого импорта — 32.43 s. Кэш — 147,311,477 bytes. `/usr/bin/time -l` для двух импортов сообщил максимум RSS 179,027,968 bytes (≈171 MiB) и peak memory footprint 87,050,432 bytes (≈83 MiB); замер относится к процессу pytest, включая Qt/pytest overhead. Полный HTML и PNG не добавлялись в Git.
6. Synthetic tests проверяют malformed/incomplete HTML, bad TGI/Base64/PNG, external image URLs, cache limit, idempotent import, Unicode/name/key search, pack filters, 64-bit Instance, bounded parser memory и Qt browser/workflow. Отдельный integration test можно повторить с внешним fixture:
   `S4MC_ICON_CATALOG_HTML="/path/to/iconsSims4.html" pytest -m integration tests/test_icon_catalog_integration.py`

**Gate пройден для локального каталога:** фактическая интеграция с Trait намеренно не выполнена; выбор возвращает отдельную catalog record и не доказывает допустимость игровых настроек. Файл пользователя и изображения остаются внешними источниками и не включаются в репозиторий. Windows-тестирование приложения остается обязательным near-final gate.

## Этап 5 — генерация и проверка

1. Реализовать отдельные XML generators для каждого подтвержденного типа tuning.
2. Реализовать STBL serializer по fixtures.
3. Подключить проверенный `PackageWriter`, прочитать созданный PACKAGE обратно.
4. Реализовать export validation report и блокировать создание результата при Error.
5. Открыть результат в Sims 4 Studio; затем проверить игру на тестовой установке и записать game build/DLC. Windows package/build validation планировать после успешной near-final проверки на macOS и до выпуска.

**Gate:** конкретные форматные риски закрыты, экспорт открывается в Sims 4 Studio и работает в игре на указанной версии; иначе MVP честно помечен как «экспорт не подтвержден». ID generator, DATA conversion и DBPF writer нельзя включить без их собственных подтверждений.

## Этап 6 — выпуск MVP

1. Добавить минимальный демонстрационный проект Mad Scientist только с подтвержденными ресурсами и DLC отметками.
2. Сначала завершить весь test suite, clean build, dependency install и smoke test на macOS.
3. Проверить лицензионные notices и список bundled dependencies.
4. На near-final версии, проверенной на macOS, выполнить обязательный Windows gate: clean dependency install, весь test suite, package/build и smoke test на чистом Windows x64; зафиксировать Node/Python versions, исключения и реальные failures.
5. Все найденные Windows issues исправить на macOS, повторить macOS suite, затем повторить Windows gate. Выпуск запрещен, пока обе платформы не проходят обязательные проверки.
6. Обновить README: поддерживаемые версии, ограничения, установка, backups и known issues.

## Следующий технический блок

Windows среда на исследовательском хосте отсутствует; S4TK `npm ci`, tests и runner запускались только на macOS ARM64. Статический dependency scan не выявил native/OS-specific packages, но это не доказывает Windows-совместимость. Windows test/build сознательно перенесен на обязательный near-final/final gate после macOS validation. До DBPF/export integration остаются: OS-level RSS/process isolation и fuzzing, license notice review, Node integration, дополнительные известные codecs, DATA→XML data-loss policy, Delta priority/SimData runtime проверки, per-type ID/override/collision rules и проверка PACKAGE через S4S/игру. Текущие project-level input/decompression limits не являются sandbox или DBPF стандартом. Эти вопросы блокируют только соответствующий format/export functionality; format-independent core и GUI этапы могут развиваться на macOS, но не должны выдавать неподтвержденный экспорт или реализовывать ID generator.

Текущий следующий продуктовый шаг — добавить только подтвержденные проектные сущности и соответствующие тесты; игровые models/editors не добавлять до определения их данных. Документы и фактический состав bootstrap синхронизированы в [журнале работ](../worklog/2026-12-20-desktop-mvp.md).
