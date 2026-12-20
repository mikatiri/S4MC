# Техническое исследование S4MC

Дата исследования: 20 декабря 2026 года
Область: материалы, перечисленные в ТЗ, доступные открытые проекты, локальные игровые ресурсы, форматы и стек MVP.

## Краткий вывод

Локальная установка The Sims 4 найдена и проверена только на чтение; версия `1.130.87.1220`. На реальных ресурсах подтверждены структура Combined Tuning, примеры Trait/Buff, связанные SimData, STBL v5, ключи локализации и части TGI. Извлеченные игровые bytes в репозиторий не добавлялись.

Практическая проверка выделила `@s4tk/models` как наиболее перспективный DBPF-кандидат: read/write/read на двух локальных пакетах сохранил неизвестные ресурсы и их сжатые payload побайтно. Это пока не production-решение для Python-приложения: библиотека на TypeScript/Node, pre-release, а полная семантическая сохранность известных ресурсов и Windows-сборка не подтверждены. Приоритет DeltaBuild над FullBuild следует из patch-семантики и содержимого локальных пакетов, но не подтвержден отдельным runtime-тестом. Для пользовательских Trait/Buff рекомендуется экспортировать парный SimData, однако обязательность для загрузки в игре не доказана. Игровые ресурсы EA не следует включать в распространяемый репозиторий или библиотеку S4MC.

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

Это доказывает сохранение неизвестных ресурсов на этих двух пакетах, но не идентичность всего PACKAGE: выходные размеры изменились, поскольку известные ресурсы могут быть повторно сериализованы/сжаты. DeltaBuild потребовал Node heap 4 GiB и явного освобождения первого разобранного объекта перед повторным чтением; с heap по умолчанию тест завершился OOM. Поэтому без ограничения памяти и потокового/инкрементального подхода библиотека может быть слишком прожорливой для desktop-интеграции.

**Решение по DBPF:** S4TK — лучший из изученных кандидатов для последующей изолированной DBPF-реализации, потому что это единственный из сравнения с успешным реальным round-trip и точным сохранением unknown payload. Это не означает, что его нужно немедленно добавлять в зависимости: S4MC написан на Python, а Node sidecar, целевой runtime, Windows, транзитивные лицензии и семантика всех сериализуемых типов требуют отдельных gates. S4Py не дает сопоставимой проверки неизвестных ресурсов/зрелости; s4pi GPLv3 и Windows/.NET-ориентирован; s4pi-reforged не заявляет готовую поддержку macOS; s4penguin пока неполон. Пока эти gates закрыты не будут, `PackageWriter` остается за интерфейсом, а экспорт не объявляется готовым.

**Следующий технический gate:** проверить выход S4TK на известных типах, включая Delta Combined Tuning, убедиться в приемлемом потреблении памяти, повторить read/write/read на Windows и проверить созданный пакет в Sims 4 Studio/игре. Исходные игровые файлы во время теста не изменялись.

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

### STBL и Resource Key

На выбранных ресурсах подтвержден логический TGI-кортеж `type:uint32`, `group:uint32`, `instance:uint64`. Для записей внутри Combined Tuning тип и группа восстанавливаются по контейнеру/узлу `<R>`, а `s` задает наблюдаемый instance ID. Для генерации новых ID, FNV hashing/salt и коллизий требуется отдельная проверка.

Примеры ключей из `SimulationDeltaBuild0.package`:

| Ресурс | Type | Group | Instance |
|---|---:|---:|---:|
| Trait `trait_Savant` | `CB5FDDC7` | `00000000` (группа Combined Tuning) | `0000000000009BC8` |
| Buff `Buff_Trait_Savant` | `6017E896` | `00000000` (группа Combined Tuning) | `0000000000009BC7` |
| SimData Trait | `545AC67A` | `005FDD0C` | `0000000000009BC8` |
| SimData Buff | `545AC67A` | `0017E8F6` | `0000000000009BC7` |

У SimData отдельный TGI; у примеров совпадает instance с `s` соответствующего tuning. Payload SimData имеет шаблон `DATA` v`0x101`, таблицы и типизированную схему: например, поля `display_name`/`trait_description` используют LocalizationKey, `icon` — ResourceKey, а списки — Vector. У всех 695 Trait и 4 695 Buff из локального Delta Combined Tuning найден парный SimData по индексам ресурсов. Mod Constructor также назначает SimData handler для Trait и Buff при экспорте. Это сильное основание включать согласованный SimData как безопасную рекомендацию в пользовательский export, но не runtime-доказательство того, что игра отвергнет ресурс без SimData.

Проверенные STBL: English `220557DA:00000000:0054935F2685AD48` и Russian `220557DA:00000000:1254935F2685AD48` из `Strings_ENG_US.package` и `Strings_RUS_RU.package`. После распаковки ресурсы имеют сигнатуру `STBL`, версию `5`, UTF-8 строки и 32-битные ключи. Поля `display_name`, `trait_description`, `buff_name` и `buff_description` указывают на ключи, а не хранят локализованный текст внутри tuning. Для выбранной пары Savant подтверждены ключи Trait `0x1C036383`, `0x974013BD` и Buff `0xD3173493`, `0x3B86D83C`; все четыре присутствуют и в English, и в Russian STBL.

Форматный payload STBL отделен от DBPF-сжатия. В проверенном ресурсе STBL v5 заголовок имеет 21 байт; строки записываются с 32-битным ключом, нулевым флагом и 16-битной длиной UTF-8. Поле общей длины считает байты строк плюс один на запись; все 58 467 записей English STBL имели нулевые flags, уникальные ключи и нулевой reserved field. В `sims4/strings/stbl.py` реализованы reader/writer этой полезной нагрузки; модуль не открывает DBPF. Синтетические unit tests покрывают пустую строку, границу `0xFFFF` UTF-8 bytes для ASCII и многобайтного Unicode, отказ при `0x10000`, непрозрачные форматные токены и повторный parse/serialize с идентичными bytes; также выполнялось in-memory чтение локальных English/Russian STBL.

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

## Нерешенные вопросы и условия перехода к реализации

- Какой диапазон game builds поддерживать, если локальный контрольный build — `1.130.87.1220`?
- Подтвердить в игре, что DeltaBuild разрешает конфликт с FullBuild как overlay; проверить преобразование DATA Combined Tuning в выходном PACKAGE.
- Обязателен ли отдельный SimData для пользовательского Trait/Buff при экспорте и загрузке в игре? До этого рекомендуется генерировать парный ресурс.
- Какие Trait/Buff доступны без DLC и подтверждается ли отсутствие DLC-зависимостей у выбранной пары в runtime?
- Как формировать новые instance IDs (включая hashing/salt) и проверять коллизии на текущем DBPF corpus?
- Проверить S4TK на Windows и известных ресурсах, измерить память, проверить транзитивные лицензии и решить, приемлем ли отдельный Node adapter/runtime.
- Какие STBL locale/language conventions, форматные токены и граничные случаи нужно поддерживать помимо проверенных UTF-8 строк?
- Подтверждает ли текущий официальный Sims 4 Studio workflow возможность независимой проверки всех нужных ресурсов? Публичный API не найден.
- Какие версии PySide6/Pydantic/lxml/Pillow/PyInstaller дают воспроизводимые сборки для macOS и Windows (включая Apple Silicon и Windows x64)?

До закрытия пунктов по игровым ресурсам и PACKAGE можно писать безопасный application/domain каркас и тесты общих моделей, но нельзя обещать экспорт рабочего мода.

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
- [S4TK DATA/SimData parser](https://github.com/sims4toolkit/models/blob/main/src/lib/resources/abstracts/data-resource.ts)
- [S4TK STBL reader](https://github.com/sims4toolkit/models/blob/main/src/lib/resources/stbl/serialization/read-stbl.ts)
- [S4TK STBL writer](https://github.com/sims4toolkit/models/blob/main/src/lib/resources/stbl/serialization/write-stbl.ts)
- [S4TK tuning resource types](https://github.com/sims4toolkit/models/blob/main/src/lib/enums/tuning-resources.ts)
- [Python 3.12 documentation](https://docs.python.org/3.12/)
- [Qt for Python documentation and licensing](https://doc.qt.io/qtforpython-6/)
- [PySide6 on PyPI](https://pypi.org/project/PySide6/)
- [Pydantic documentation](https://pydantic.dev/docs/validation/latest/get-started/)
- [lxml on PyPI](https://pypi.org/project/lxml/)
- [Pillow on PyPI](https://pypi.org/project/Pillow/)
- [pytest on PyPI](https://pypi.org/project/pytest/)
- [EA User Agreement](https://www.ea.com/legal/user-agreement)
