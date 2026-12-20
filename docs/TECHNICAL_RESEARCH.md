# Техническое исследование S4MC

Дата исследования: 20 декабря 2026 года
Область: материалы, перечисленные в ТЗ, доступные открытые проекты, локальные игровые ресурсы, форматы и стек MVP.

## Краткий вывод

Локальная The Sims 4 `1.130.87.1220` и Mods проверялись только для чтения; игровые и сторонние payload в репозиторий не копировались. Подтверждены STBL v5, Combined Tuning в XML и DATA, примеры Trait/Buff/SimData и round-trip через S4TK 0.6.14 на FullBuild, DeltaBuild и двух отдельных пользовательских PACKAGE. Неизвестные payload и TGI сохранились; на Delta DATA `0x0101` преобразуется в XML, и нормализованное DOM-содержимое стабильно при повторном чтении. Это не доказывает lossless сохранение исходных бинарных таблиц или каждого неизвестного поля.

S4TK остается исследовательским кандидатом, не production-зависимостью: Windows не тестировалась; DeltaBuild требует существенной памяти; npm audit сообщил 7 затронутых package entries (1 low, 6 moderate) из трех уникальных advisories. У двух транзитивных package manifests нет поля `license`, хотя их приложенные LICENSE-файлы проверены и содержат MIT. Исследовательский runner не изолирован sandbox-ом и не ограничивает размер/распаковку входа. Эксперименты с пятью user-mod PACKAGE и исходниками показывают разные FNV32/FNV64/high-bit схемы и противоречивые рекомендации. Алгоритм ID, runtime-приоритет DeltaBuild, необходимость SimData, интеграция Node/Python и корректность PACKAGE в игре остаются открытыми. План переведен на macOS-first: Windows обязательна для финального gate, но тестируется на near-final сборке после проверки на Mac. GUI, модели приложения, редакторы и генераторы в этом исследовательском этапе не создавались.

## Проведенная проверка

### Mod Constructor 5

Изучены README, структура исходников, `Trait.cs`, `TraitExportContext.cs`, `Buff.cs` и `BuffExportContext.cs` репозитория [Zerbu/Mod-Constructor-5](https://github.com/Zerbu/Mod-Constructor-5). README описывает проект как визуальный конструктор, перечисляет настройку технического ID и override instance key, пользовательский tuning, связанные элементы и экспорт; проект объявлен частично снятым с активной разработки, кроме аварийных исправлений.

Наблюдения по исходникам:

- Код разделен на типы элементов, компоненты, редакторы и экспортные контексты; Trait может иметь Trait- и Buff-компоненты.
- Trait export явно задает tuning class/type/module (`Trait`, `trait`, `traits.traits`), формирует ссылку на вложенный/связанный buff и ставит tuning в очередь экспорта. Это полезный ориентир архитектуры, но не полная спецификация реального игрового ресурса.
- Buff делегирует генерацию общему `SharedBuffTuner`; отдельных полей в двух небольших классах недостаточно, чтобы восстановить корректную схему XML или все правила игры.
- В `References` репозитория лежат бинарные сборки `s4pi.*`, в том числе Package и STBL библиотеки. Наличие DLL не доказывает кроссплатформенность, актуальность или право включить ее в S4MC.
- В корне изученного снимка репозитория не найден файл LICENSE. Пока автор не подтвердит лицензию, исходный код и DLL не копировать и не распространять. Использовать только как исследовательский материал с указанием источника.

**Решение:** перенять концептуальное разделение моделей/компонентов/экспорта, но не переносить код, игровые поля или шаблоны. Описание выше основано на снимке репозитория, проверенном 20.12.2026.

### Sims 4 Studio

Проверены [официальный форум](https://sims4studio.com/), его [страница текущих Open Beta версий](https://sims4studio.com/board/6/download-sims-studio-open-version), страницы [версии для Windows](https://sims4studio.com/thread/562/sims-4-studio-windows-wishes) и [версии для Mac](https://sims4studio.com/thread/6065/sims-studio-mac-apple-blossom), а также [руководство форума по Python scripting](https://sims4studio.com/thread/15145/started-python-scripting). Страницы форума указывают на отдельные сборки для Mac и Windows; руководство по scripting говорит, что Sims 4 Studio для его прохождения не требуется.

В исследованных материалах не обнаружена документация публичного API или стабильного протокола автоматизации S4S. Репозиторий исходного кода также не обнаружен; сторонний проект `s4pi-reforged` прямо называет Sims 4 Studio закрытым программным обеспечением. Это не доказывает отсутствие любого внутреннего интерфейса, но не дает основания делать интеграцию обязательной.

**Решение:** S4S — независимое средство ручной проверки/просмотра результата, не runtime-зависимость и не API-контракт S4MC. Интеграцию отложить до документированного способа взаимодействия.

### Mod Constructor, S4CL и открытые игровые моды

Изучены README и список tuning каталога [DeviantGameMods/Sims4CommunityLibrary](https://github.com/DeviantGameMods/Sims4CommunityLibrary), а также его раздел `Tunings`. В README S4CL описан как API/framework для игровых модов, с доступом к известным tuning identifiers и отдельной документацией. Сам проект не является описанием полного формата Trait/Buff для настольного редактора.

README заявляет лицензию **CC BY 4.0**. Это позволяет повторное использование с соблюдением условий атрибуции лицензии, но не разрешает включать в библиотеку S4MC данные EA или код других авторов без проверки их происхождения и лицензий. На этом этапе код S4CL в S4MC не переносится.

Упоминания «оригинальных игровых ресурсов» в ТЗ требуют локального анализа установленной игры. Такие ресурсы не были доступны в репозитории и не загружались извне. Политика продукта: индексировать ресурсы из указанных пользователем локальных файлов, хранить локально, не синхронизировать и не поставлять игровые бинарные данные.

### DBPF / PACKAGE

Рассмотрены несколько разных по готовности вариантов:

| Проект | Что подтверждено просмотренными материалами | Ограничения для MVP |
|---|---|---|
| [Sims4Tools / s4pe](https://github.com/s4ptacle/Sims4Tools) | Открытый C# solution с s4pe и наборами `s4pi`/resource wrappers. В `README` и `s4pi/gpl-3.0.txt` указана GNU GPL v3. | Текущая поддержка Sims 4, запись произвольных ресурсов, кроссплатформенность и возможность использования в приложении требуют отдельной проверки. |
| [S4Py](https://github.com/thequux/s4py) | Python-проект содержит `DbpfPackage`; README говорит о просмотре пакетов и сборке из дерева loose resources. | README сам называет проект ранним и ограниченным; LICENSE в просмотренном корне отсутствует. Не выбирать без проверки версий формата, тестов и прав. |
| [s4pi-reforged](https://github.com/HrBingR/s4pi-reforged) | Rust; README заявляет merge/unmerge PACKAGE, extraction thumbnails, совместимость с пакетами S4S и поддержку Windows/Linux. LICENSE — GNU GPL v3. | README говорит, что Mac support запланирован. Инструмент ориентирован на объединение/разъединение, не подтвержден как библиотека генерации произвольных DBPF ресурсов. GPL и отдельный исполняемый процесс требуют отдельного лицензионного/архитектурного решения. |
| [s4penguin](https://github.com/CptKirklnd/s4penguin) | Небольшая Python-переимплементация, README заявляет Python 3.14+, в `lib` есть Package/refpack модули. | README помечает extraction как незавершенный, изменение/создание и тесты — как TODO; LICENSE не обнаружен. Не подходит как проверенная основа. |
| [S4TK models](https://github.com/sims4toolkit/models) | TypeScript/Node, MIT; содержит DBPF `Package` API и модели игровых ресурсов. | Авторы помечают проект как pre-release; Python-интеграции нет, требуется отдельная проверка Windows и зависимостей при распространении. |
| DLL из Mod Constructor 5 | Найдены `s4pi.Package.dll`, `s4pi.StblResource.dll` и другие бинарные зависимости. | Для этих артефактов в просмотренных материалах не подтверждена отдельная лицензия, исходники, сборка для macOS или поддержка целевой версии игры. |

Проверка подтверждает наличие существующих инструментов и разных реализаций, но **не** подтверждает один готовый, лицензированно пригодный, кроссплатформенный пакетный builder. Не реализовывать собственный DBPF по предположениям и не объявлять один из кандидатов production-ready.

#### Проверка read/write и выбор кандидата

На локальной macOS-системе временно проверен `@s4tk/models` **0.6.14** через Node.js 22.14.0. Для каждого пакета выполнялся `read → write → read`; сравнивались число ресурсов и исходные сжатые bytes ресурсов с незарегистрированными типами:

| Пакет | Ресурсов | Unknown-type ресурсов | Вход → выход | Результат |
|---|---:|---:|---:|---|
| `SimulationFullBuild0.package` | 59 820 | 42 739 | 24 788 352 → 24 296 997 bytes | Число ресурсов совпало; все unknown compressed payload побайтно совпали. |
| `SimulationDeltaBuild0.package` | 132 250 | 91 573 | 70 628 857 → 66 519 201 bytes | Число ресурсов совпало; все unknown compressed payload побайтно совпали. |

Повторная проверка воспроизводимым runner-ом из [`research/s4tk`](../research/s4tk/README.md) уточнила результаты. На FullBuild вход 24 788 352 bytes, выход 24 296 997 bytes; 59 820 ресурсов, из них 42 739 raw/unknown. На DeltaBuild вход 70 628 857 bytes, выход 66 519 201 bytes; 132 250 ресурсов, из них 91 573 raw/unknown. В обоих входных пакетах и после двух циклов совпали полный TGI set и compressed payload всех raw resources; два повторных выходных PACKAGE побайтно совпали. Размеры входа и выхода отличаются, поэтому весь PACKAGE не byte-identical.

На каждом игровом PACKAGE runner также проверил hash одного распознанного ресурса на класс (XML, SimData и ObjectDefinition, если тип был в пакете), их распознаваемые type counts и семантическую нормализацию Combined Tuning. Это ограниченные probes, а не исчерпывающая проверка каждого известного ресурса. FullBuild Combined Tuning: 84 группы, 20 351 tuning, 141 Trait, 1 787 Buff; на входе и выходе XML. DeltaBuild: 122 группы, 47 198 tuning, 695 Trait, 4 695 Buff; исходный DATA v`0x0101` после записи S4TK становится XML. Повторный output стабилен, но сохранение исходного binary encoding DATA не подтверждено и фактически не выполняется.

Два пользовательских PACKAGE были протестированы отдельно, с явной provenance `user-mod`, без извлечения payload в репозиторий: один содержал 51 ресурс (29 XML, 4 SimData, 18 STBL, без raw unknown), второй — 184 ресурса (34 XML, 16 SimData, 126 STBL, 7 DDS, один raw unknown). TGI сохранились; raw unknown во втором пакете совпал побайтно; оба output совпали побайтно с соответствующими входами и повторными сериализациями. Эти два примера не представляют все Mods.

По checkpoint-измерениям FullBuild занимал до ~1.14 GiB RSS; DeltaBuild достигал ~1.52 GiB RSS при parse/write checkpoints и ~2.59 GiB V8 heap used при повторном чтении. Eager `toTuning()` для всех 47 198 записей Delta завершился OOM при heap 4 GiB; runner считает узлы прямо в DOM, не создавая массив из всех tuning-моделей. Это существенное ограничение для полного извлечения/редактирования Combined Tuning.

**Решение по DBPF:** S4TK 0.6.14 — ведущий кандидат для отдельного исследовательского CLI/adapter-а, не production dependency и не sandbox. Lockfile фиксирует 46 packages. macOS dependency scan не нашел native binaries, OS/CPU restrictions или install scripts; `npm audit` сообщил 7 затронутых package entries (1 low, 6 moderate, без high/critical), подробно разобранных ниже. У `exif-parser@0.1.12` и `silent-dxt-js@0.0.3` отсутствует поле `license` в package manifest, но оба приложенных LICENSE-файла проверены и содержат MIT. Перед распространением нужен license notice review. Node bridge, исправление/принятие security risks, exhaustive known-resource semantics, Windows и проверка в S4S/игре остаются блокерами DBPF integration/export, но не базового macOS project core.

#### Детализация npm audit и совместимости обновлений

Предыдущий `npm audit` по закрепленному lockfile сообщил 7 затронутых package entries: 1 low и 6 moderate, без high/critical. Это семь package-level записей, затронутых каскадной зависимостью, а не семь независимых первопричин: advisory pages дают три уникальных GHSA. В текущей командной среде `node`/`npm` отсутствуют, поэтому audit не был повторно запущен; версии сверены с lockfile, а диапазоны исправлений — с опубликованными advisory pages.

| Package entry | Версия | Severity и проблема | Исправление upstream | Влияние на runner и безопасное обновление |
|---|---:|---|---|---|
| `fast-xml-parser` | 4.5.7 | Low `GHSA-474x-hrwr-fgx4`: квадратичный CPU при `stopNodes` с незакрытыми тегами; требует включенной non-default опции. Moderate `GHSA-7cfw-w2rf-f3jc`: квадратичный сканер атрибутов в `XMLValidator.validate()`/`XMLParser.parse(xml, true)`. | Low исправлен в 5.12.0; Moderate — в 5.12.1. | S4TK `xml-dom@0.2.6` вызывает `parser.parse(xml)` без validation flag и не задает `stopNodes`; эти две конкретные уязвимые ветви не достигнуты проверенным путем парсинга. Переход с 4.x на 5.12.1 major и не разрешен текущим диапазоном `^4.2.5`; override не считать безопасным без upstream совместимости и полного round-trip. |
| `@s4tk/xml-dom` | 0.2.6 | Moderate — транзитивная запись по цепочке `fast-xml-parser`; отдельного собственного дефекта в advisory нет. | Требуется обновление зависимости на исправленную ветку fast-xml-parser 5.12.1+ и выпуск совместимой версии `xml-dom`. | Используется Combined Tuning XML parser; проверенный путь не вызывает уязвимую validation/stop-node функциональность. Без новой upstream версии или собственного тестированного патча обновление не безопасно. |
| `@s4tk/models` | 0.6.14 | Moderate — транзитивная запись по цепочке `@s4tk/xml-dom`/`fast-xml-parser`; пакет сам не является первопричиной advisory. | Требуется совместимое обновление нижележащих S4TK packages. | Используется самим runner; риск зависит от обработки XML выше. Нет протестированного безопасного bump, а изменение версий может затронуть Combined Tuning serialization. |
| `file-type` | 16.5.4 | Moderate `GHSA-5v7r-6r5c-r473`: бесконечный цикл ASF parser-а при malformed zero-size sub-header. | Исправлено в 21.3.1. | Присутствует в image/Jimp dependency chain. Runner не вызывает `file-type` явно; достижимость через внутренний image parsing не воспроизведена и не исключена для других PACKAGE. Переход 16.x→21.x major, требуется совместимый выпуск Jimp/S4TK и отдельные image tests. |
| `@jimp/core` | 0.22.12 | Moderate — транзитивный `file-type@16.5.4`; `@jimp/core` зависит от `file-type ^16.5.4`. | Нужен upstream выпуск, совместимый с `file-type@21.3.1`, либо отдельный подтвержденный патч. | Runner не вызывает Jimp API явно; уязвимая ASF detection ветвь не была воспроизведена. Не заменять dependency override-ом без image codec tests. |
| `@jimp/custom` | 0.22.12 | Moderate — наследует `file-type` через `@jimp/core`. | То же, что для `@jimp/core`. | Не вызывается runner-ом напрямую; остается частью dependency tree. Обновление Jimp major line требует проверки S4TK API и всех используемых изображений. |
| `@s4tk/images` | 0.2.4 | Moderate — image dependency chain приводит к `@jimp/core`/`file-type`. | Требуется совместимый выпуск `@s4tk/images`/Jimp на исправленных версиях. | Есть среди зависимостей `@s4tk/models`; запуск на выбранных PACKAGE не доказал, что любая image detection path недостижима. Не обновлять без image-resource regression tests. |

Не обновлять транзитивные пакеты одной лишь npm override записью. Безопасный вариант появится только после compatible upstream releases или локального минимального patch, проверки API, `npm ci`, тестов known/unknown resources, DATA→XML, image resources, memory и повторной сериализации. В текущем этапе зависимости не изменялись.

#### Безопасность исследовательского runner-а

Runner — отдельный CLI, но **не sandbox и не изоляция от ОС**. Он обрабатывает один выбранный `.package`, не запускает TS4SCRIPT, но не ограничивает размер файла, число ресурсов, суммарный размер распакованных ресурсов, compression ratio, CPU time или RSS. На проверенном DeltaBuild (132 250 ресурсов; 70 MB input) RSS достигал порядка 1.5 GB, повторный parse использовал около 2.5 GB V8 heap, а eager extraction всех tuning записей ранее завершилась OOM при heap 4 GB. Это экспериментально подтверждает риск чрезмерной памяти на легитимном пакете; поведение для специально сформированного compression bomb не тестировалось.

Собственный `readCombinedPayloadKinds()` проверяет DBPF signature/version, границы некоторых header/index reads и bounds выбранных Combined payloads. Он не является полным валидатором индекса: не проверяет все overlaps, все resource ranges, согласованность каждого declared decompressed size и общий allocation budget. Дальше пакет передается S4TK с `recoveryMode: true`; это режим восстановления, а не гарантия безопасной обработки malformed input. Неправильный input может быть отвергнут, вызвать исключение или потребовать чрезмерных ресурсов; memory safety/DoS testing для произвольных файлов не выполнялось.

Дополнительные наблюдения:

- Никакие `.ts4script` не выполняются. Runner отказывает по расширению; переименование файла только обходит этот UX guard, но `.package` parser не является script runtime и не запускает его содержимое.
- Input canonicalize-ится через `realpathSync`, но файл читается по пути несколько раз: локальная подмена между reads создает TOCTOU риск.
- Output boundary проверяется лексически через `path.relative`; symlink в одном из родительских компонентов output path может перенаправить запись. Для новых output файлов установлен `wx`, но это не заменяет canonical path validation.
- `engines.node` требует `>=18.16.0`, тогда как runtime guard проверяет только Node major `<18`; Node `18.0–18.15` может ошибочно пройти guard.
- Ошибки header/index в части проверок явные, но полного набора malformed DBPF fixtures и resource-count/size fuzz tests нет. Никакого RCE, исполнения пользовательского кода или записи в оригинальный PACKAGE в проверенных сценариях не обнаружено.

До интеграции с недоверенными файлами рекомендуется: отдельный worker/process с OS memory limit и hard timeout; initial package cap 512 MiB; per-resource decompressed cap 128 MiB; aggregate decompressed cap 1–2 GiB; лимит количества ресурсов (например, 250 000, выше проверенных 132 250 с запасом); проверка arithmetic overflow, DBPF index/resource bounds, overlaps, declared sizes и compression ratio до allocation; один open file descriptor/immutable input snapshot; canonicalize output parent после создания и запрет symlink escape. Эти цифры — предлагаемые стартовые ограничения, не подтвержденный форматный стандарт; их нужно проверить на более широком наборе легитимных game/mod PACKAGE. Не выполнять parser в API/UI process и не полагаться на `--max-old-space-size` как на hard RSS cap.

### Пользовательские Mods: отдельный источник

В `Documents/Electronic Arts/The Sims 4/Mods` инвентаризированы 1 904 `.package` и 88 `.ts4script`. Выбранные `.package` использовались отдельно от оригинальной игры как дополнительные примеры структуры, TGI и hashing; каждый запуск runner-а помечался `user-mod`. Содержимое TS4SCRIPT не читалось и не запускалось. Ни один package mod payload не копировался в S4MC. Будущая функция анализа Mods должна оставаться отдельной от каталога оригинальной игры.

### XML Tuning для Trait и Buff

#### Локальная установка и версия

- Установленная игра: `/Applications/EA Games/The Sims 4.app`.
- Версия в `Documents/Electronic Arts/The Sims 4/GameVersion.txt`: `1.130.87.1220`; значение совпадает с `packversion` в `Contents/Delta/EP21/Version.ini`.
- Заголовки/индексы DBPF и выбранные payload в `Contents/Data/Client`, `Contents/Data/Simulation` и `Contents/Delta` читались локально; файлы игры и каталоги пользователя не изменялись, извлеченные bytes не сохранялись.
- Архивы имеют DBPF v2.1. Ресурсы и их TGI исследовались in-memory; извлеченные payload не сохранялись в репозитории.

#### Combined Tuning и структура записей

В `SimulationFullBuild0.package` найден Combined Tuning `62E94D38:00000000:F1352E740C4710BA` с XML root `<combined>`. В `SimulationDeltaBuild0.package` есть ресурс с тем же TGI, исходный распакованный payload начинается с `DATA` и имеет версию `0x101`; S4TK при чтении переводит его в XML DOM для доступа к tuning. Это подтверждает, что декодеру нужны как минимум оба входных представления, а не только отдельные XML-файлы.

В локальном FullBuild S4TK обнаружил 84 группы, 141 Trait и 1 787 Buff; в DeltaBuild — 122 группы, 695 Trait и 4 695 Buff. `trait_Savant` и `Buff_Trait_Savant` присутствуют в обоих наборах. Наличие одного и того же TGI в двух пакетах вместе с более полным набором записей в Delta согласуется с ролью Delta как патча/оверлея. **Рабочая гипотеза при разрешении конфликтов — DeltaBuild выше FullBuild**, но локальная проверка чтения не доказывает фактический runtime load order и не заменяет проверку с игрой. Каталог ресурсов должен хранить обе версии с их источником; не схлопывать конфликт молча.

В Combined Tuning XML ресурсы сгруппированы по `<R n="trait">` и `<R n="buff">`. Пример записи использует `<I c="Trait" i="trait" m="traits.traits" n="trait_Savant" s="39880">`; связанный Buff — `<I c="Buff" i="buff" m="buffs.buff" n="Buff_Trait_Savant" s="39879">`. Атрибуты `c`, `i`, `m`, `n` и `s` несут разные сведения: класс, тип tuning, модуль, игровое имя и instance ID.

Связь Trait → Buff в проверенном примере задается полем `<L n="buffs"><U><T n="buff_type">39879</T></U></L>`; значение `39879` сопоставляется с `s="39879"` записи Buff. Другие ссылки могут быть представлены как `<r x="...">`, которые разрешаются через индексированные узлы в `<g>`. Поэтому нельзя сводить все ссылки к одному виду или считать любое значение `T` текстом.

S4TK описывает Combined Tuning как контейнер, где тип отдельного tuning выводится из имени узла `<R>`, а группа совпадает с группой Combined Tuning ресурса. Для этого локального контейнера group равен `0`. Таблица типов S4TK содержит Trait `0xCB5FDDC7`, Buff `0x6017E896`, Combined Tuning `0x62E94D38`, SimData `0x545AC67A` и STBL `0x220557DA`. Эти сведения подтверждают чтение выбранных примеров, но сами по себе не доказывают правила генерации произвольных mod instance IDs.

#### Проверка сохранности Combined Tuning DATA → XML

Runner сравнивает хэш нормализованного XML DOM, группы и число tuning-записей для Combined Tuning, полученного из исходного PACKAGE, и того же ресурса после `write → read`, а затем после второго цикла. На локальном DeltaBuild `DATA v0x0101` распознается по DBPF payload, S4TK строит из него DOM и записывает ресурс как XML; повторное чтение XML дает тот же normalized XML hash, группы и счетчики Trait/Buff. Тем самым подтверждается стабильность **представленной в DOM структуры**, которую эта версия S4TK декодировала и затем сериализовала. Хэш вычисляет тот же S4TK, а не независимый декодер.

Это не является доказательством полного семантического равенства исходных бинарных bytes и XML или гарантией lossless round-trip:

- XML не хранит исходное DATA-кодирование, бинарные offsets, layout и служебные таблицы; после сериализации восстановить исходный DATA payload невозможно.
- Конвертер строит XML из распознанных им таблиц/ссылок. Поля и таблицы DATA, которые не входят в используемое представление, не проверены на сохранение; неизвестный `DataType` может привести к ошибке вместо переноса как неизвестного поля.
- Любые элементы/атрибуты, которые успешно представлены в DOM и переживают конвертер, участвуют в normalized hash, но это не охватывает данные, не попавшие в DOM. Проверка не сопоставляет все исходные поля DATA с независимым XML oracle.
- Комментарии требуют отдельной `commentMap` при некоторых путях extraction/serialization. Вызов `CombinedTuningResource.from()` в runner-е не передает такую карту, поэтому сохранность исходных комментариев в общем случае не гарантируется.
- Повторная сериализация проверяет устойчивость одного и того же parser/converter/writer, а не корректность всех известных и неизвестных полей. Upstream fixture-тесты S4TK подтверждают отдельные примеры DOM-конверсии, но не закрывают эти ограничения для локального Delta ресурса.

Итог: говорить можно о проверенной повторной читаемости и стабильности нормализованного DOM на выбранном локальном ресурсе. Нельзя называть DATA→XML преобразование lossless или использовать его как гарантию сохранения неизвестных бинарных данных. При DBPF-интеграции это преобразование должно быть явным изменением формата, с исходным resource provenance и предупреждением/блокировкой для round-trip workflows, где важно сохранить DATA.

### STBL и Resource Key

На выбранных ресурсах подтвержден логический TGI-кортеж `type:uint32`, `group:uint32`, `instance:uint64`. Для записей внутри Combined Tuning тип и группа восстанавливаются по контейнеру/узлу `<R>`, а `s` задает наблюдаемый instance ID. DBPF resource TGI, tuning identity `<i,s>` и STBL string key — разные уровни идентификаторов; их нельзя смешивать в одном генераторе.

### Новые tuning Instance ID: hashing, override и коллизии

Исходник Mod Constructor 5 [`FNVHasher.cs`](https://github.com/Zerbu/Mod-Constructor-5/blob/ab7df5b0aa89a9d2e74054653093ee33a04ab10f/Constructor5.Base/ExportSystem/Tuning/FNVHasher.cs) реализует FNV-1 для ASCII lowercase и отдельные FNV24/FNV32/FNV64 helper-ы с фиксированными стандартными offset bases. Параметр `highBit` не является salt: реализация ставит старший бит через OR; отдельного seed/salt-аргумента в этом helper-е нет. В S4CL [`CommonResourceUtils`](https://github.com/DeviantGameMods/Sims4CommunityLibrary/blob/a36107dbf1fab0b8e4bd1a87b1bdaadd41d5d8a5/Scripts/sims4communitylib/utils/common_resource_utils.py) имеет параметр `seed` (по умолчанию FNV offset basis), обрабатывает lowercase UTF-8 bytes и тоже предлагает `high_bit`; это начальное состояние конкретного helper-а, не доказательство общего per-mod salt runtime. [S4CL guide](https://github.com/DeviantGameMods/Sims4CommunityLibrary/blob/a36107dbf1fab0b8e4bd1a87b1bdaadd41d5d8a5/Documents/GitHub/WhenToUseFNV32And64.txt) говорит «обычно FNV64», перечисляет типы, для которых используют FNV32, и отдельно рекомендует high bit только для некоторых clone-ресурсов. `CreateCustomTrait` также упоминает `LIFESTYLE` среди FNV32 случаев, которого нет в общем списке, а custom Trait/Buff tutorials просят отключать high bit, что расходится с Mod Constructor generator path. String-table string key (FNV32) и STBL resource instance ID (FNV64 in the tutorial) — разные уровни ключей. Эти различия не дают общей нормативной спецификации.

Read-only анализ пяти user-mod PACKAGE (не игровых ресурсов) проверил 287 tuning XML `<I>` nodes: resource TGI instance совпал с XML `s` у всех 287. Три Trait-focused package одной creator-family содержали 99 nodes; 98 совпали с FNV32+high-bit Mod Constructor candidate, один — нет. В package с 154 tuning nodes FNV64+high-bit совпал у 154/154; в другом package из 34 nodes 29 совпали с FNV32+high-bit и 5/34 с FNV64+high-bit. Сравнение сделано с Mod Constructor ASCII algorithm, не доказывает универсальность, особенно для non-ASCII имен, и не устанавливает правила для всех tuning types. Payload и индивидуальные имена/ID mods в репозиторий не копировались.

В [ElementTuning.cs](https://github.com/Zerbu/Mod-Constructor-5/blob/ab7df5b0aa89a9d2e74054653093ee33a04ab10f/Constructor5.Base/ExportSystem/Tuning/Utilities/ElementTuning.cs) Mod Constructor строит имя из project ID и user-facing ID, добавляет suffix при необходимости, а автоматически вычисленный ключ отправляет в FNV32 с `highBit=true`; также учитывает `Force31BitKey`. FNV64 — отдельный helper класса `FNVHasher`. `InstanceKeyOverride` применяется как явно заданный ключ; локализация интерфейса прямо говорит о default replacements. Это описывает поведение Mod Constructor, но не runtime load/override semantics игры и не общий алгоритм сообщества. S4CL рекомендует делать имена уникальными для снижения риска конфликтов; проверенного общего collision detector или автоматического re-key rule не найдено.

**Итог:** hashing, bit width, high-bit convention и override зависят от вида ресурса/инструмента и остаются недостаточно подтвержденными для генератора. Генератор ID не реализовывался. Нужны больше независимых эталонных примеров и проверка получившихся ключей в игре; collisions следует диагностировать, а не автоматически разрешать без установленного правила.

Примеры ключей из `SimulationDeltaBuild0.package`:

| Ресурс | Type | Group | Instance |
|---|---:|---:|---:|
| Trait `trait_Savant` | `CB5FDDC7` | `00000000` (группа Combined Tuning) | `0000000000009BC8` |
| Buff `Buff_Trait_Savant` | `6017E896` | `00000000` (группа Combined Tuning) | `0000000000009BC7` |
| SimData Trait | `545AC67A` | `005FDD0C` | `0000000000009BC8` |
| SimData Buff | `545AC67A` | `0017E8F6` | `0000000000009BC7` |

У SimData отдельный TGI; у примеров совпадает instance с `s` соответствующего tuning. Payload SimData имеет шаблон `DATA` v`0x101`, таблицы и типизированную схему: например, поля `display_name`/`trait_description` используют LocalizationKey, `icon` — ResourceKey, а списки — Vector. У всех 695 Trait и 4 695 Buff из локального Delta Combined Tuning найден парный SimData по индексам ресурсов. Mod Constructor также назначает SimData handler для Trait и Buff при экспорте. Это сильное основание включать согласованный SimData как безопасную рекомендацию в пользовательский export, но не runtime-доказательство того, что игра отвергнет ресурс без SimData.

Проверенные STBL: English `220557DA:00000000:0054935F2685AD48` и Russian `220557DA:00000000:1254935F2685AD48` из `Strings_ENG_US.package` и `Strings_RUS_RU.package`. После распаковки ресурсы имеют сигнатуру `STBL`, версию `5`, UTF-8 строки и 32-битные ключи. Поля `display_name`, `trait_description`, `buff_name` и `buff_description` указывают на ключи, а не хранят локализованный текст внутри tuning. Для выбранной пары Savant подтверждены ключи Trait `0x1C036383`, `0x974013BD` и Buff `0xD3173493`, `0x3B86D83C`; все четыре присутствуют и в English, и в Russian STBL.

Форматный payload STBL отделен от DBPF-сжатия. В проверенном ресурсе STBL v5 заголовок имеет 21 байт; строки записываются с 32-битным ключом, нулевым флагом и 16-битной длиной UTF-8. Поле общей длины считает байты строк плюс один на запись; все 58 467 записей English STBL имели нулевые flags, уникальные ключи и нулевой reserved field. В `sims4/strings/stbl.py` реализованы reader/writer этой полезной нагрузки; модуль не открывает DBPF. Сериализация не менялась. Также выполнялось in-memory чтение локальных English/Russian STBL.

Полный набор из 11 тестов `tests/test_stbl.py` и их проверяемые сценарии:

| Тест | Сценарий и утверждение |
|---|---|
| `test_round_trip_utf8_and_empty_values` | ASCII, кириллица и пустая строка сериализуются в заданную бинарную структуру и читаются обратно. |
| `test_round_trip_maximum_utf8_entry_length` | ASCII и Unicode ровно по `0xFFFF` UTF-8 bytes; повторный parse/serialize дает те же entries и bytes. |
| `test_round_trip_format_tokens_without_interpreting_them` | `{0}`, `%s`, `%%1$s`, `{name}` и XML-подобный текст остаются непрозрачными строковыми значениями при round-trip. |
| `test_rejects_unsupported_header_and_entry_flags` | Версия 4 вызывает `Unsupported STBL version`; ненулевой entry flag вызывает `unsupported flags`. |
| `test_rejects_truncated_file_header` | Payload короче 21-byte header вызывает `header is truncated`. |
| `test_rejects_nonzero_reserved_header_bytes` | Мутация reserved byte вызывает `reserved header bytes`. |
| `test_rejects_internal_compression_flag` | Ненулевой флаг внутреннего сжатия вызывает `Internally compressed`. |
| `test_rejects_mismatched_string_length` | Измененное aggregate `string_length` вызывает `string length does not match`. |
| `test_rejects_entry_count_mismatch` | Заявленное число записей больше помещающегося payload вызывает `entry count exceeds`. |
| `test_rejects_malformed_entry_headers` | Данные сконструированы так, чтобы пройти предварительную проверку count и оборвать header второй записи; отдельно неверная длина value вызывает `value is truncated`. |
| `test_rejects_invalid_entries_and_trailing_data` | Лишний byte, invalid UTF-8, duplicate key и строка длинее `uint16` каждый приводят к ожидаемой ошибке; ошибки проверяются по тексту, а не только по типу исключения. |

`python3 -m unittest discover -s tests -v` подтверждает 11/11 успешных тестов. Ранее заголовок отдельной записи проверялся обрезанным одиночным entry, но срабатывала более ранняя проверка количества; тест исправлен на двух-entry payload, чтобы фактически дойти до ошибки truncated entry header.

Поля `icon` ссылаются на отдельный PNG Resource Key; другие игровые поля могут ссылаться на аудио и иные ресурсы. Эти payload не нужны, чтобы разобрать структуру tuning, SimData и STBL, но могут потребоваться игре для соответствующей функции/отображения. В репозитории сохраняются только синтетические тесты и метаданные ключей, не извлеченные ресурсы и не тексты EA.

## Стек и совместимость

| Компонент | Предварительная оценка |
|---|---|
| Python 3.12 | Оставить кандидатом настольного приложения, как требует ТЗ; зафиксировать после проверки доступности wheel для целевых ОС/архитектур и пакета сборки. |
| Python игры | В ТЗ указан 3.7. Форумное руководство S4S 2018 года использует Python 3.7, но сама страница отмечает, что версии игры меняются. Текущий runtime не подтвержден. Никогда не запускать код игры интерпретатором приложения; целевую версию TS4SCRIPT проверять отдельно для поддерживаемой версии игры. |
| PySide6 / Qt Widgets | Официальные Python bindings для Qt 6; подходят по назначению и для кроссплатформенного GUI. Qt for Python документирует LGPLv3/GPLv3 и коммерческое лицензирование. Для распространения приложения нужно отдельно проверить выбранный режим связывания, уведомления и требования к Qt libraries. |
| Pydantic | Подходит для валидации JSON доменных моделей. Официальная документация указывает поддержку Python 3.10+ для актуальной ветки; это совместимо с Python 3.12. Предпочтителен Pydantic v2 после закрепления версии. |
| lxml | Подходит для обработки и проверки XML, но игровые схемы/правила нельзя выдумывать. Проверить wheels для сборочных платформ и точный license notice конкретной версии. |
| SQLite, `json`, `zipfile`, `logging`, `xml.etree` | Стандартная библиотека Python — стартовая опора для локальных метаданных, JSON, ZIP и диагностики. Наличие zipfile не означает поддержку DBPF. |
| Pillow | Пригодится для базовой обработки изображений; до использования проверить целевые wheels и условия распространения выбранной версии. |
| pytest | Подходит для unit- и интеграционных проверок форматов, когда появятся подтвержденные fixtures. |
| PyInstaller | Оставить кандидатом сборки из ТЗ. Пока нет manifest и выбранной версии Python, совместимость конкретных Qt plugins/wheels на macOS и Windows не проверялась. |

Источники подтверждают назначение и базовые лицензии Qt/PySide, но это не заменяет проверку полных notices каждой закрепленной версии и зависимостей транзитивного графа. Сторонние библиотеки добавлять только после фиксации версий и проверки их официальной лицензии.

## Лицензии, контент и границы использования

1. **The Sims 4 / EA:** [EA User Agreement](https://www.ea.com/legal/user-agreement) определяет EA Services как лицензируемые и ограничивает копирование/изменение/распространение, кроме разрешенных случаев. Это не юридическое заключение о каждом моде; S4MC не распространяет извлеченные ресурсы EA и просит пользователя явно указать локальную установку.
2. **Mod Constructor 5:** исходники открыты для чтения на GitHub, но LICENSE в корне просмотренного репозитория не обнаружен. Не копировать код, XML, DLL и не предполагать разрешение на распространение.
3. **Sims 4 Studio:** исходники/API не получены. Не декомпилировать и не использовать неподтвержденный протокол; использовать программу только как независимый инструмент создателя.
4. **Sims4CommunityLibrary:** README заявляет CC BY 4.0. Любое дальнейшее включение собственного кода требует атрибуции и проверки фактической лицензии конкретного файла; игровые данные исключены из распространяемой библиотеки.
5. **DBPF проекты:** Sims4Tools/s4pe содержит GNU GPL v3; `s4pi-reforged` также GPLv3. S4TK models 0.6.14 имеет MIT license, но обозначен как pre-release; он выбран только как лучший исследовательский кандидат, не как поставляемая зависимость. В проверенных корнях S4Py, s4penguin и Mod Constructor 5 лицензия не была обнаружена.
6. **Qt/PySide:** официальная документация указывает LGPLv3/GPLv3 или коммерческую лицензию. Обязателен отдельный checklist упаковки и юридическая проверка выбранного варианта распространения.
7. **S4TK models:** MIT, но проект обозначен авторами как pre-release. Использовался как независимый справочник и временный инструмент пакетных round-trip проверок; в S4MC код или игровые payload не копировались.

## Итог статусов исследования

### Экспериментально подтверждено

- Локальный build `1.130.87.1220`, выбранная Trait/Buff/SimData/STBL структура и Combined Tuning одного TGI в FullBuild XML и Delta DATA; исходники игры и Mods не менялись.
- Python STBL suite: 11 unit tests проходят, включая требуемые поврежденные заголовки; сериализация не менялась.
- S4TK 0.6.14 round-trip на FullBuild, DeltaBuild и двух user-mod PACKAGE: сохранение TGI и raw unknown compressed payload на проверенных пакетах, стабильная повторная сериализация, выбранные known-type probes.
- Combined DATA v`0x0101` парсится, при записи нормализуется в XML, повторно читается и дает прежний normalized DOM hash/группы/счетчики на выбранном локальном ресурсе. Это не доказывает lossless сохранение исходного binary layout, непредставленных полей или комментариев.
- Пять отдельных пользовательских mod PACKAGE дали описанные выше совпадения candidate hashes; пользовательские PACKAGE не смешивались с original game inputs.
- Locked S4TK dependency tree установился на macOS ARM64/Node 22.14.0; в установленном дереве не обнаружены native binaries, OS/CPU restrictions или install scripts.
- Исходники `@s4tk/xml-dom@0.2.6` показывают вызов `XMLParser.parse(xml)` без validation flag/`stopNodes`, поэтому две fast-xml-parser advisory paths не достигнуты в просмотренном XML parsing call path. `file-type` advisory не воспроизводилась через конкретный runner путь.

### Подтверждено только документацией/исходниками

- FNV-1 variants, ASCII lowercase, optional high-bit OR, InstanceKeyOverride и generated naming описаны в просмотренных Mod Constructor sources; рекомендации по FNV32/FNV64 и high bit расходятся между S4CL tutorials.
- Node публикует Windows installer; текущие JS dependency manifests не задают OS/CPU restriction. Это обосновывает возможность отдельного теста, но не совместимость S4TK на Windows.
- Mod Constructor назначает SimData handler для Trait/Buff при экспорте; S4CL tutorial также включает SimData в clone workflow. Это рекомендация инструментов, не runtime-доказательство необходимости.
- Три upstream GHSA страницы описывают два fast-xml-parser CPU DoS случая и один file-type ASF infinite-loop DoS, с исправлениями соответственно в fast-xml-parser 5.12.0/5.12.1 и file-type 21.3.1. Совместимость этих major upgrades с текущим S4TK graph не доказана.
- Рекомендованные верхние границы PACKAGE/resource/decompressed data и worker limits в разделе безопасности — предложения для будущей интеграции, не проверенные спецификацией DBPF значения.

### Гипотезы и ограничения

- DeltaBuild как override над FullBuild согласуется с локальными данными, но runtime precedence не проверена.
- FNV/hash/high-bit patterns из сторонних mods являются наблюдаемыми кандидатами, а не общей спецификацией; salt, universal override и collision resolution не установлены.
- SimData рекомендуется включать для экспортируемых Trait/Buff, но возможность/невозможность загрузки без него в игре не проверялась.
- Windows S4TK/npm/test execution, все известные resource codecs, S4S/game validation и production suitability не подтверждены. S4TK dependency tree имеет 7 затронутых audit entries и два package manifest без license metadata.
- Eagerly materializing все Delta tuning через `toTuning()` превысило 4 GiB heap; memory-efficient application behavior не решено.
- Невалидированный, намеренно malformed DBPF может вызвать чрезмерное потребление памяти/CPU или parser errors; adversarial fuzzing и hard resource limits не проводились.

### Риски, блокирующие DBPF integration/export

- Не установлен безопасный контракт для недоверенных PACKAGE: нет hard limits по input/decompressed size, resource count, compression ratio, CPU/RSS; header/index validation неполная.
- Не решены совместимые обновления npm dependencies и итоговый license notice review; текущие исправленные upstream версии требуют major-line compatibility tests.
- S4TK использует значительную память на DeltaBuild; Node/Python process boundary и гарантии worker isolation еще не выбраны.
- Проверены только ограниченные known-resource probes; не все известные codecs/unknown structures подтверждены.
- DATA `0x0101` нормализуется в XML с устойчивым DOM на выбранном ресурсе, но непредставленные бинарные данные/комментарии не гарантированы.
- Windows, Sims 4 Studio и in-game validation отсутствуют; нельзя заявлять готовый portable writer или совместимый output.

### Риски, не блокирующие дальнейшую macOS-first разработку

- Windows environment отсутствует: это не блокирует core work на macOS, но Windows clean install/build/test остается обязательным перед релизом.
- DBPF и DATA→XML ограничения блокируют соответствующий package/export functionality, но не JSON project storage, format-independent services или локальный UI.
- Неизвестные правила новых Instance ID/overrides/collisions блокируют только генератор ключей и ресурсный export; типизированное хранение уже заданных Resource Keys возможно.
- Runtime необходимость SimData и Delta precedence блокируют только автоматические game-data/export decisions; их можно представлять как unresolved provenance-aware metadata.

## Нерешенные вопросы и условия перехода к реализации

- Какой диапазон game builds поддерживать, если локальный контрольный build — `1.130.87.1220`?
- Какие Trait/Buff доступны без DLC и подтверждается ли отсутствие DLC-зависимостей у выбранной пары в runtime?
- Подтвердить в игре load order FullBuild/DeltaBuild, runtime необходимость SimData и преобразованный DATA Combined Tuning.
- Установить per-type instance ID rules, hashing/seed/high-bit conventions, override behavior и collision diagnostics на проверенных fixtures; генератор пока запрещен.
- Перед DBPF integration: пересмотреть npm findings, проверить совместимые dependency updates, установить input limits/worker isolation, расширить known-codec tests и проверить Node/Python integration.
- Windows `npm ci`, runner, сборка и smoke tests обязательны для near-final/final release gate после macOS validation; отсутствие Windows в исследовательской среде не блокирует начало общего project core.
- Проверить STBL locale/language conventions на большем наборе реальных локалей; текущий parser/writer ограничен проверенным STBL v5 payload.
- Подтверждает ли текущий официальный Sims 4 Studio workflow возможность независимой проверки всех нужных ресурсов? Публичный API не найден.
- Какие версии PySide6/Pydantic/lxml/Pillow/PyInstaller дают воспроизводимые сборки для macOS и Windows (включая Apple Silicon и Windows x64)?

**Статус перехода:** технического основания блокировать начало общего project core на macOS больше нет; следующий этап может реализовывать локально сохраняемый проект и форматонезависимые сервисы без генерации игровых ресурсов. Неразрешенные Resource Key, SimData, Delta priority и DBPF вопросы блокируют только соответствующие генераторы/export claims. Windows остается обязательным до выпуска приложения, не ранним gate для macOS разработки.

## Список источников

Дата доступа для web-страниц и GitHub-материалов: 20.12.2026.

- [Техническое задание S4MC](../Техническое_задание.md)
- [Mod Constructor 5 — README](https://github.com/Zerbu/Mod-Constructor-5/blob/master/README.md)
- [Mod Constructor 5 — Trait.cs](https://github.com/Zerbu/Mod-Constructor-5/blob/master/Constructor5.Elements/Traits/Trait.cs)
- [Mod Constructor 5 — Buff.cs](https://github.com/Zerbu/Mod-Constructor-5/blob/master/Constructor5.Elements/Buffs/Buff.cs)
- [Sims 4 Studio — официальный форум](https://sims4studio.com/)
- [Sims 4 Studio — Open Beta releases](https://sims4studio.com/board/6/download-sims-studio-open-version)
- [Sims 4 Studio — Python scripting tutorial](https://sims4studio.com/thread/15145/started-python-scripting)
- [Sims4CommunityLibrary — README и лицензия](https://github.com/DeviantGameMods/Sims4CommunityLibrary/blob/main/README.md)
- [Sims4CommunityLibrary — tuning files](https://github.com/DeviantGameMods/Sims4CommunityLibrary/tree/main/Tunings)
- [Sims4Tools / s4pe](https://github.com/s4ptacle/Sims4Tools)
- [Sims4Tools — GPL v3](https://github.com/s4ptacle/Sims4Tools/blob/develop/s4pi/gpl-3.0.txt)
- [S4Py](https://github.com/thequux/s4py)
- [s4pi-reforged — README](https://github.com/HrBingR/s4pi-reforged/blob/main/README.md)
- [s4pi-reforged — GNU GPL v3](https://github.com/HrBingR/s4pi-reforged/blob/main/LICENSE)
- [s4penguin](https://github.com/CptKirklnd/s4penguin)
- [S4TK models — README and MIT license](https://github.com/sims4toolkit/models)
- [S4TK models — MIT license text](https://github.com/sims4toolkit/models/blob/main/LICENSE)
- [S4TK Combined Tuning resource](https://github.com/sims4toolkit/models/blob/main/src/lib/resources/combined-tuning/combined-tuning-resource.ts)
- [S4TK Combined Tuning extraction](https://github.com/sims4toolkit/models/blob/main/src/lib/resources/combined-tuning/serialization/extract-tuning.ts)
- [S4TK Combined Tuning DATA/XML conversion](https://github.com/sims4toolkit/models/blob/main/src/lib/resources/combined-tuning/serialization/convert-combined-binary-to-xml.ts)
- [S4TK XML DOM parser](https://github.com/sims4toolkit/xml-dom/blob/c76df57e6c60d7eefbfd35c3b3fb6af919f1971b/src/lib/nodes.ts)
- [S4TK DATA/SimData parser](https://github.com/sims4toolkit/models/blob/main/src/lib/resources/abstracts/data-resource.ts)
- [S4TK STBL reader](https://github.com/sims4toolkit/models/blob/main/src/lib/resources/stbl/serialization/read-stbl.ts)
- [S4TK STBL writer](https://github.com/sims4toolkit/models/blob/main/src/lib/resources/stbl/serialization/write-stbl.ts)
- [S4TK tuning resource types](https://github.com/sims4toolkit/models/blob/main/src/lib/enums/tuning-resources.ts)
- [Mod Constructor 5 — FNVHasher.cs](https://github.com/Zerbu/Mod-Constructor-5/blob/ab7df5b0aa89a9d2e74054653093ee33a04ab10f/Constructor5.Base/ExportSystem/Tuning/FNVHasher.cs)
- [Mod Constructor 5 — ElementTuning.cs](https://github.com/Zerbu/Mod-Constructor-5/blob/ab7df5b0aa89a9d2e74054653093ee33a04ab10f/Constructor5.Base/ExportSystem/Tuning/Utilities/ElementTuning.cs)
- [Mod Constructor 5 — InstanceKeyOverride wording](https://github.com/Zerbu/Mod-Constructor-5/blob/ab7df5b0aa89a9d2e74054653093ee33a04ab10f/Constructor5.Base/LocalizationSystem/LocalizableTextStringsXML.xml)
- [Sims4CommunityLibrary — FNV32/FNV64 and high-bit guide](https://github.com/DeviantGameMods/Sims4CommunityLibrary/blob/a36107dbf1fab0b8e4bd1a87b1bdaadd41d5d8a5/Documents/GitHub/WhenToUseFNV32And64.txt)
- [Sims4CommunityLibrary — custom Trait guide](https://github.com/DeviantGameMods/Sims4CommunityLibrary/blob/a36107dbf1fab0b8e4bd1a87b1bdaadd41d5d8a5/Documents/GitHub/CreateCustomTrait.txt)
- [Sims4CommunityLibrary — custom Buff guide](https://github.com/DeviantGameMods/Sims4CommunityLibrary/blob/a36107dbf1fab0b8e4bd1a87b1bdaadd41d5d8a5/Documents/GitHub/CreateCustomBuff.txt)
- [Sims4CommunityLibrary — CommonResourceUtils FNV helpers](https://github.com/DeviantGameMods/Sims4CommunityLibrary/blob/a36107dbf1fab0b8e4bd1a87b1bdaadd41d5d8a5/Scripts/sims4communitylib/utils/common_resource_utils.py)
- [Node.js Windows installation guidance](https://nodejs.org/en/download)
- [npm advisory: fast-xml-parser ReDoS](https://github.com/advisories/GHSA-7cfw-w2rf-f3jc)
- [npm advisory: fast-xml-parser quadratic stop-node scan](https://github.com/advisories/GHSA-474x-hrwr-fgx4)
- [npm advisory: file-type infinite loop](https://github.com/advisories/GHSA-5v7r-6r5c-r473)
- [Python 3.12 documentation](https://docs.python.org/3.12/)
- [Qt for Python documentation and licensing](https://doc.qt.io/qtforpython-6/)
- [PySide6 on PyPI](https://pypi.org/project/PySide6/)
- [Pydantic documentation](https://pydantic.dev/docs/validation/latest/get-started/)
- [lxml on PyPI](https://pypi.org/project/lxml/)
- [Pillow on PyPI](https://pypi.org/project/Pillow/)
- [pytest on PyPI](https://pypi.org/project/pytest/)
- [EA User Agreement](https://www.ea.com/legal/user-agreement)
