# План разработки MVP S4MC

Статус: уточнен после read-only исследования локальной игры и user Mods; приложение и генераторы не начинать до закрытия технических gates
Дата: 20 декабря 2026 года
Базовые документы: [исследование](./TECHNICAL_RESEARCH.md), [архитектура](./ARCHITECTURE.md)

Задачи намеренно малы и имеют критерий завершения. Следующий этап не считается начатым до выполнения блокирующих проверок текущего этапа.

## Этап 1 — исследование игровых форматов

1. **Подтвердить локальный источник данных.** Получить путь к установленной игре и поддерживаемый game build; доступ только на чтение.
   - Готово: `GameVersion.txt` и `EP21/Version.ini` совпадают на `1.130.87.1220`; игровые файлы не изменялись.
2. **Собрать минимальный fixture set.** Выбрать по одному существующему Trait, Buff, соответствующим tuning/SimData и STBL.
   - Форматный пример выбран: `trait_Savant` → `Buff_Trait_Savant`, оба SimData и English/Russian STBL; TGI и package source описаны в исследовании. DLC/runtime dependency еще не проверена. Payload EA не сохраняется и не публикуется.
3. **Проверить понятие Resource Key.** Сопоставить тип/группу/instance и отображение в сторонних инструментах; отдельно проверить instance key generation и collisions.
   - Для выбранных ресурсов подтверждены ширины type/group/instance и вывод key из Combined Tuning. Проверены Mod Constructor/S4CL источники и candidate hashes на пяти сторонних mod PACKAGE; правила по type/high-bit расходятся. Генерация ID, salt/seed convention и collision handling остаются открытыми, генератор не реализовывать.
4. **Сравнить DBPF writers.** Проверить s4pi/s4pe, S4Py и подходящие альтернативы: чтение, запись, сжатие, unknown resource preservation, OS targets, лицензии.
   - S4TK models 0.6.14 прошел воспроизводимые round-trip на FullBuild, DeltaBuild и двух user-mod PACKAGE на macOS: TGI и проверенные raw/unknown payload сохранены, повторные outputs стабильны; выбраны ограниченные known-type probes. Delta DATA v`0x0101` после записи становится XML. Интеграция заблокирована: Node/Python bridge, память/материализация 47k tuning, Windows, непроверенные known codecs, 7 npm audit findings, legal notice review и отсутствие проверки в игре. Два transitive package manifest не указывают license field, но их отдельные LICENSE files прочитаны и содержат MIT.
5. **Проверить STBL и XML round-trip.** Подтвердить STBL v5, Unicode, format tokens и Combined Tuning XML/DATA.
   - STBL payload reader/writer реализован; 11 tests покрывают Unicode/длину UTF-8, форматные токены, повторный round-trip, truncated/malformed headers, reserved bytes, внутреннее сжатие, `string_length` и count mismatch. Сериализация не менялась. Локальные English/Russian STBL проверены in-memory. FullBuild XML и DeltaBuild DATA одного TGI подтверждены; S4TK DATA→XML normalization наблюдалась, Delta patch precedence остается гипотезой.
6. **Отделить original game и user Mods.** Игровые ресурсы брать только из игровых PACKAGE; Mods использовать лишь как provenance-marked дополнительные примеры.
   - Инвентаризированы 1 904 `.package` и 88 `.ts4script`; содержимое TS4SCRIPT не читалось и не запускалось. Пять отдельных пользовательских PACKAGE использовались для агрегированного hash анализа, два — для round-trip; ни один mod payload не сохранялся в репозитории. Будущий анализ пользовательских PACKAGE должен быть отдельной функцией.

## Этап 2 — ядро проекта

1. Добавить `pyproject.toml`, поддерживаемую версию Python, dev dependencies и license audit policy.
2. Создать Pydantic-модели `Project`, `Trait`, `Buff`, localization и domain IDs без игровых полей, не подтвержденных этапом 1.
3. Реализовать JSON project repository, миграцию schema version и atomic save/backup.
4. Реализовать Resource Key только с проверенными fixtures.
5. Реализовать relationship service и диагностику dangling references.
6. Добавить pytest для модели, сохранения/открытия, миграции, ошибок/неизвестных данных и связей.

**Gate:** чистая среда запускает тесты; test project сохраняется, закрывается и повторно открывается без потери данных.

## Этап 3 — каркас GUI

1. Создать запуск приложения и базовое главное окно PySide6.
2. Добавить навигацию, project panel, рабочую область, properties panel и нижний output panel.
3. Связать GUI с ProjectService, не с файловыми сериализаторами напрямую.
4. Добавить create/open/save project flows и отображение валидаторных сообщений.
5. Проверить ручной smoke test и сборку на macOS и Windows.

**Gate:** создание, закрытие, открытие и сохранение пустого проекта работают на обеих ОС.

## Этап 4 — редакторы элементов

1. Реализовать базовый Trait Editor на подтвержденных полях.
2. Реализовать Buff Editor на подтвержденных полях.
3. Добавить создание/удаление связей Trait ↔ Buff и переход к связанному объекту.
4. Реализовать XML editor с исходным текстом, предупреждениями об unknown content и запретом тихой перезаписи.
5. Реализовать STBL editor для verified localization format.

**Gate:** каждый editor сохраняет проект, unknown XML не пропадает, связи корректно валидируются.

## Этап 5 — генерация и проверка

1. Реализовать отдельные XML generators для каждого подтвержденного типа tuning.
2. Реализовать STBL serializer по fixtures.
3. Подключить проверенный `PackageWriter`, прочитать созданный PACKAGE обратно.
4. Реализовать export validation report и блокировать создание результата при Error.
5. Открыть результат в Sims 4 Studio; затем проверить игру на тестовой установке и записать game build/DLC.

**Gate:** экспорт открывается в Sims 4 Studio и работает в игре на указанной версии; иначе MVP честно помечен как «экспорт не подтвержден».

## Этап 6 — выпуск MVP

1. Добавить минимальный демонстрационный проект Mad Scientist только с подтвержденными ресурсами и DLC отметками.
2. Запустить весь тестовый набор на macOS/Windows.
3. Проверить лицензионные notices и список bundled dependencies.
4. Собрать приложения для обеих ОС и проверить чистые установки.
5. Обновить README: поддерживаемые версии, ограничения, установка, backups и known issues.

## Следующий технический блок

Windows среда на исследовательском хосте отсутствует: Node.js/npm выполнены только на macOS ARM64. Статический dependency scan не выявил native/OS-specific packages, но это не доказывает Windows-совместимость. Следующие gates: выполнить `npm ci` и runner на Windows; решить security/license findings и memory/Node integration; проверить известные codecs шире выбранных probes; подтвердить Delta priority и SimData в игре; проверить PACKAGE через S4S/игру. Не начинать GUI, application models, editors или ID/PACKAGE generators до закрытия gates.
