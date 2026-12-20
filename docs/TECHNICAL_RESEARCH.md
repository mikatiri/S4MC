# Техническое исследование S4MC

Дата исследования: 20 декабря 2026 года
Область: материалы, перечисленные в ТЗ, доступные открытые проекты, локальные игровые ресурсы, форматы и стек MVP.

## Краткий вывод

Локальная The Sims 4 `1.130.87.1220` и Mods проверялись только для чтения; игровые и сторонние payload в репозиторий не копировались. Подтверждены STBL v5, Combined Tuning в XML и DATA, примеры Trait/Buff/SimData и round-trip через S4TK 0.6.14 на FullBuild, DeltaBuild и двух отдельных пользовательских PACKAGE. Неизвестные payload и TGI сохранились; на Delta DATA `0x0101` преобразуется в XML, и нормализованное DOM-содержимое стабильно при повторном чтении. Это не доказывает lossless сохранение исходных бинарных таблиц или каждого неизвестного поля.

После отдельного security hardening этапа locked S4TK tree проходит `npm audit` без findings. Runner проверяет DBPF header/index и resource budgets до S4TK, читает источник в один snapshot и ограничивает работу отдельного Node worker timeout-ом и V8 heap cap. Это не OS sandbox и не hard RSS limit. FullBuild/DeltaBuild повторно прошли runner на macOS ARM64; Windows не тестировалась. S4TK остается исследовательским кандидатом: неизвестны алгоритм ID, runtime-приоритет DeltaBuild, необходимость SimData, интеграция Node/Python и корректность PACKAGE в игре. Два транзитивных package manifests не имеют поля `license`, хотя их приложенные LICENSE-файлы проверены и содержат MIT. План macOS-first: Windows обязательна для финального gate, но тестируется на near-final сборке после проверки на Mac. На момент закрытия именно исследовательского этапа GUI, модели приложения, редакторы и генераторы не создавались; минимальный project bootstrap реализован позднее и описан в [roadmap](./DEVELOPMENT_ROADMAP.md) и [worklog](../worklog/2026-12-20-desktop-mvp.md).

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

**Решение по DBPF:** S4TK 0.6.14 — ведущий кандидат для отдельного исследовательского CLI/adapter-а, не production dependency и не sandbox. Current lockfile содержит 104 packages; clean `npm ci` проходит, `npm audit` сообщает 0 vulnerabilities. Runner hardening устранил известные input/path/TOCTOU gaps, но OS-level RSS isolation, adversarial fuzzing и исчерпывающие known-resource tests не выполнены. У `exif-parser@0.1.12` и `silent-dxt-js@0.0.3` отсутствует поле `license` в package manifest, хотя приложенные LICENSE-файлы проверены и содержат MIT; перед распространением нужен license notice review. Node bridge, known-resource semantics, Windows и проверка в S4S/игре остаются блокерами DBPF integration/export, но не базового macOS project core.

#### Детализация npm audit и совместимости обновлений

Исходный lockfile содержал семь affected package entries (1 low, 6 moderate) по трем первичным GHSA. Зависимости затем обновлены и проверены на Node.js 22.14.0/macOS ARM64. Текущий `npm audit --prefix research/s4tk` сообщает **0 vulnerabilities**.

| Исходная package entry | До исправления | Severity / проблема | Исправление и проверка |
|---|---|---|---|
| `fast-xml-parser` | 4.5.7 | Low `GHSA-474x-hrwr-fgx4`: квадратичный CPU при `stopNodes` с незакрытыми тегами, если включена эта опция. Moderate `GHSA-7cfw-w2rf-f3jc`: квадратичный поиск при XML validation. | Override на 5.12.1 (Low fix 5.12.0, Moderate fix 5.12.1). Полный S4TK round-trip FullBuild/DeltaBuild подтвердил чтение Combined Tuning на проверенных fixtures. |
| `@s4tk/xml-dom` | 0.2.6 | Транзитивная Moderate запись по fast-xml-parser, отдельного GHSA у xml-dom нет. | Версия не менялась; parser 5.12.1 установлен override-ом. Проверены FullBuild XML и преобразованный Delta DATA→XML round-trip. Исходный parser call path не включает `stopNodes` и не запрашивает validation. |
| `@s4tk/models` | 0.6.14 | Транзитивная Moderate запись по цепочке `@s4tk/xml-dom` → fast-xml-parser. | Версия намеренно закреплена. FullBuild/DeltaBuild дважды прочитаны и записаны с прежним TGI, raw payload и normalized Combined Tuning semantics. |
| `file-type` | 16.5.4 | Moderate `GHSA-5v7r-6r5c-r473`: бесконечный цикл ASF detection на malformed zero-size sub-header. После перехода обнаружен также `GHSA-j47w-4g3g-c36v`: ZIP decompression-bomb DoS в ветке `file-type` 20.0.0–21.3.1. | Override на 21.3.2; исправляет оба диапазона. Мalformed ASF repro завершился в отдельном subprocess за timeout. |
| `@jimp/core` | 0.22.12 | Transitive dependency на старый `file-type`; CommonJS-вызов ожидает `fromBuffer`. | Версия остается 0.22.12; `patch-package` patch меняет локальный image detector на dynamic import `fileTypeFromBuffer`. Clean `npm ci` применил patch; PNG detection smoke test прошел. |
| `@jimp/custom` | 0.22.12 | Cascade entry от `@jimp/core`/`file-type`, не отдельная первопричина. | Транзитивная цепочка очищена через исправленный `file-type` и патч `@jimp/core`; итоговый `npm audit` — 0. |
| `@s4tk/images` | 0.2.4 | Cascade entry image dependency chain, не отдельная первопричина. | Версия не менялась; прицельные проверки ASF rejection и Jimp-to-file-type API прошли. Все image codecs исчерпывающе не тестировались. |

Обновление fast-xml-parser было major override относительно заявленного диапазона `@s4tk/xml-dom`, поэтому оно не принималось по одной лишь совместимости semver: его проверили на XML/DATA fixtures через полный игровой round-trip. file-type 21.3.2 требует Node `>=20`; runner floor поднят до Node 20.0.0. Изменение `@jimp/core` ограничено одним patch-file и проверено на clean install и PNG signature detection. Это подтверждает совместимость только в текущем закрепленном research graph и на macOS/Node 22.14.0, не доказывает все возможные Jimp codecs или Windows.

#### Безопасность исследовательского runner-а

Runner остается research-only, **не является OS sandbox и не имеет hard RSS limit**. Перед S4TK parsing теперь выполняется preflight DBPF 2.1: минимальная длина header 96 bytes, signature/version, максимальное число index entries, границы всего index и каждого resource payload, отсутствие overlaps с header/index, поддерживаемый compression type, согласованность declared sizes и bounded ZLIB decompression. Internal compression объявленный размер проверяется до parser-а; поврежденный внутренний stream дополнительно ограничен worker timeout-ом.

| Ограничение runner-а | Лимит | Основание/проверка |
|---|---:|---|
| Input PACKAGE | 512 MiB | FullBuild 23.6 MiB, DeltaBuild 67.4 MiB; проверяется до чтения всего файла. |
| DBPF index entries | 150,000 | Выше проверенного Delta index (135,699 записей, включая deleted records). |
| Stored/decompressed resource | 128 MiB | Выше крупнейшего измеренного game resource (~32.5 MiB). |
| Aggregate declared decompression | 1 GiB | Выше проверенных FullBuild/DeltaBuild aggregates (~120/155 MiB). |
| Compression ratio | 1024:1 | Выше измеренного Delta max (~261:1). |
| Worker wall time | 15 минут | Parent прекращает дочерний Node process по timeout. |
| V8 old-space | 4 GiB | Ограничивает V8 heap worker-а, но не external buffers, native allocations, parent process или суммарный OS RSS. |

До parser-а input открывается один раз, проверяется как regular file, читается в snapshot и передается worker-у через stdin. Выходной parent directory canonicalize-ится через `realpath`; после создания каталога проверка повторяется. Unit tests подтверждают отказ для symlink output escape, oversized input, truncated/bad DBPF header, out-of-bounds index/resource, declared-size mismatch, excessive compression ratio, unsupported compression и invalid Node version.

`npm test --prefix research/s4tk` — 20 тестов проходят, включая malformed ASF subprocess test и Jimp/file-type ESM compatibility test. `npm ci --prefix research/s4tk` применил сохраненный patch; `npm audit --prefix research/s4tk` сообщил 0 vulnerabilities. Повторный FullBuild/DeltaBuild round-trip прошел с preflight и worker limits; worker RSS в финальных прогонах колебался около 1.0–1.2 GiB FullBuild и 1.85–1.91 GiB DeltaBuild. Parent держит snapshot до завершения worker-а, поэтому общий RSS процесса выше worker-only метрик. OS memory pressure, экстремальные native allocations и произвольный fuzz corpus не тестировались.

Дополнительные ограничения:

- Никакие `.ts4script` не выполняются. CLI принимает только `.package`; DBPF parser не является script runtime и не загружает TS4SCRIPT код.
- Лимиты являются project policy, не DBPF стандартом; нестандартный, но легитимный пользовательский PACKAGE выше порогов будет отклонен.
- Worker V8 heap cap не заменяет OS resource limits/job object, а ограничения parser-а не являются proof against every malformed input.
- Windows, все Jimp codecs, полная fuzzing-матрица, S4S и in-game output validation по-прежнему не проверены. Runner не подключать к API/UI процессу и не считать production sandbox.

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
- Hardened runner `npm test` — 20/20; clean `npm ci` применил локальный Jimp compatibility patch, `npm audit` — 0 vulnerabilities. Preflight limits и malformed ASF termination проверены на macOS/Node 22.14.0.
- После hardening FullBuild и DeltaBuild заново прошли worker round-trip: RSS разных запусков составил около 1.0–1.2 GiB и 1.85–1.91 GiB соответственно; результаты сохраняют TGI, unknown raw payload и повторную сериализацию. Эти RSS значения не включают parent process holding the source snapshot.
- Combined DATA v`0x0101` парсится, при записи нормализуется в XML, повторно читается и дает прежний normalized DOM hash/группы/счетчики на выбранном локальном ресурсе. Это не доказывает lossless сохранение исходного binary layout, непредставленных полей или комментариев.
- Пять отдельных пользовательских mod PACKAGE дали описанные выше совпадения candidate hashes; пользовательские PACKAGE не смешивались с original game inputs.
- Locked S4TK dependency tree установился на macOS ARM64/Node 22.14.0; в установленном дереве не обнаружены native binaries или OS/CPU restrictions. Требует postinstall только воспроизводимый `patch-package` patch.
- Три первоначальных upstream GHSA и дополнительная ZIP-bomb advisory, обнаруженная после обновления `file-type`, закрыты в текущем lockfile; подробности версий и проверки приведены выше.

### Подтверждено только документацией/исходниками

- FNV-1 variants, ASCII lowercase, optional high-bit OR, InstanceKeyOverride и generated naming описаны в просмотренных Mod Constructor sources; рекомендации по FNV32/FNV64 и high bit расходятся между S4CL tutorials.
- Node публикует Windows installer; текущие JS dependency manifests не задают OS/CPU restriction. Это обосновывает возможность отдельного теста, но не совместимость S4TK на Windows.
- Mod Constructor назначает SimData handler для Trait/Buff при экспорте; S4CL tutorial также включает SimData в clone workflow. Это рекомендация инструментов, не runtime-доказательство необходимости.
- Upstream advisories описывают fast-xml-parser CPU DoS, file-type ASF infinite-loop и file-type ZIP decompression-bomb DoS; npm audit подтверждает отсутствие уязвимых package versions в текущем lockfile. Совместимость проверена на используемых игровых package paths, но не для каждого возможного XML/image input.
- Текущие PACKAGE/resource/decompression/time/heap limits прошли проверенные FullBuild/DeltaBuild fixtures, но являются проектными порогами, не нормативными значениями DBPF.

### Гипотезы и ограничения

- DeltaBuild как override над FullBuild согласуется с локальными данными, но runtime precedence не проверена.
- FNV/hash/high-bit patterns из сторонних mods являются наблюдаемыми кандидатами, а не общей спецификацией; salt, universal override и collision resolution не установлены.
- SimData рекомендуется включать для экспортируемых Trait/Buff, но возможность/невозможность загрузки без него в игре не проверялась.
- Windows S4TK/npm/test execution, все известные resource codecs, S4S/game validation и production suitability не подтверждены. Два package manifests не содержат license metadata; приложенные LICENSE-файлы проверены как MIT, но distribution notice review остается открытым.
- Eagerly materializing все Delta tuning через `toTuning()` превысило 4 GiB heap; memory-efficient application behavior не решено.
- Остаточные malformed DBPF inputs могут вызвать parser errors или нагрузку в пределах установленных limits; adversarial fuzzing, OS-level RSS isolation и проверка внешней памяти/native allocations не проводились.

### Риски, блокирующие DBPF integration/export

- Для DBPF integration не хватает OS-level RSS/process isolation и fuzzing; текущие in-process/preflight budgets и worker timeout уменьшают, но не исключают DoS risk.
- npm advisory remediations совместимы с проверенными fixtures, но итоговый license notice review и policy для postinstall patch еще нужны перед распространением.
- Node/Python process boundary приложения и гарантии worker isolation еще не выбраны; S4TK использует значительную память на DeltaBuild даже после memory-efficient runner changes.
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
- Перед DBPF integration: подтвердить OS-level process/RSS limits, fuzz malformed DBPF, расширить known-codec tests, пройти license notice review и проверить Node/Python integration.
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
- [npm advisory: file-type ZIP decompression bomb](https://github.com/advisories/GHSA-j47w-4g3g-c36v)
- [Python 3.12 documentation](https://docs.python.org/3.12/)
- [Qt for Python documentation and licensing](https://doc.qt.io/qtforpython-6/)
- [PySide6 on PyPI](https://pypi.org/project/PySide6/)
- [Pydantic documentation](https://pydantic.dev/docs/validation/latest/get-started/)
- [lxml on PyPI](https://pypi.org/project/lxml/)
- [Pillow on PyPI](https://pypi.org/project/Pillow/)
- [pytest on PyPI](https://pypi.org/project/pytest/)
- [EA User Agreement](https://www.ea.com/legal/user-agreement)
