# План разработки MVP S4MC

Статус: уточнен после read-only исследования локальной игры `1.130.87.1220`
Дата: 20 декабря 2026 года
Базовые документы: [исследование](./TECHNICAL_RESEARCH.md), [архитектура](./ARCHITECTURE.md)

Задачи намеренно малы и имеют критерий завершения. Следующий этап не считается начатым до выполнения блокирующих проверок текущего этапа.

## Этап 1 — исследование игровых форматов

1. **Подтвердить локальный источник данных.** Получить путь к установленной игре и поддерживаемый game build; доступ только на чтение.
   - Готово: `GameVersion.txt` и `EP21/Version.ini` совпадают на `1.130.87.1220`; игровые файлы не изменялись.
2. **Собрать минимальный fixture set.** Выбрать по одному существующему Trait, Buff, соответствующим tuning/SimData и STBL.
   - Форматный пример выбран: `trait_Savant` → `Buff_Trait_Savant`, оба SimData и English/Russian STBL; TGI и package source описаны в исследовании. DLC/runtime dependency еще не проверена. Payload EA не сохраняется и не публикуется.
3. **Проверить понятие Resource Key.** Сопоставить тип/группу/instance и отображение в сторонних инструментах; отдельно проверить instance key generation и collisions.
   - Для выбранных ресурсов подтверждены ширины type/group/instance и вывод key из Combined Tuning. Генерация новых IDs, hashing/salt и collisions остаются открытыми.
4. **Сравнить DBPF writers.** Проверить s4pi/s4pe, S4Py и подходящие альтернативы: чтение, запись, сжатие, unknown resource preservation, OS targets, лицензии.
   - S4TK models 0.6.14 предварительно выбран как лучший кандидат: read/write/read на локальных FullBuild и DeltaBuild сохранил количество ресурсов и все unknown compressed payload побайтно. Интеграция не принята: Python/Node bridge, память DeltaBuild, Windows, известные ресурсы и транзитивные лицензии требуют проверки.
5. **Проверить STBL и XML round-trip.** Подтвердить STBL v5, Unicode, format tokens и Combined Tuning XML/DATA.
   - STBL payload reader/writer реализован; тесты покрывают UTF-8 границу `0xFFFF`, переполнение, Unicode, форматные токены и повторный byte-identical round-trip. Локальные English/Russian STBL проверены in-memory. FullBuild XML и DeltaBuild DATA для одного TGI подтверждены; Delta patch precedence пока только рабочая гипотеза, проверка преобразования/экспорта и поведения в игре открыта.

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

Сначала проверить S4TK на Windows и известных ресурсах, зафиксировать memory profile, оценить Node adapter и транзитивные лицензии; отдельно подтвердить DeltaBuild precedence и SimData-политику в игре. Не начинать production-генерацию PACKAGE до этих gates и проверки результата в Sims 4 Studio/игре. Переход к GUI и полноценным редакторам остается закрыт.
