# Архитектура S4MC

Статус: project core, Trait model/editor, portable user-image assets и привязка отдельного Icon Catalog reference реализованы и проверены тестами на macOS ARM64. Иконка каталога не назначает Trait Game Resource Key и не подтверждает игровые настройки. Buff, игровая генерация и resource export не реализованы. S4TK 0.6.14 остается исследовательским кандидатом, DBPF/export integration заблокирована. Windows — обязательная near-final/final платформа.
Дата: 20 декабря 2026 года
Исходные требования: [Техническое задание](../Техническое_задание.md)
Выводы и ограничения исследования: [TECHNICAL_RESEARCH.md](./TECHNICAL_RESEARCH.md)
Результаты первого рабочего GUI и project storage: [worklog](../worklog/2026-12-20-desktop-mvp.md)

## 1. Границы первой версии

S4MC — настольный редактор проектов модов, а не замена игровому runtime и не универсальный декомпилятор игры. MVP проектируется для Trait/Buff и связанных ресурсов, но генерация PACKAGE не считается готовой до проверки отдельного DBPF-адаптера на реальных локальных fixtures.

Первая техническая цель — безопасный переносимый проект, его типизированные модели, редактируемое XML и локализация, валидаторы и независимые генераторы. GUI вызывает application services и не сериализует игровое tuning самостоятельно.

### Не входит в подтвержденный объем сейчас

- Готовые игровые XML-шаблоны без проверенного источника.
- Выдуманные игровые поля или общая схема для всех типов элементов.
- Свой DBPF/PACKAGE writer, пока не проверен существующий кандидат и формат.
- TS4SCRIPT builder, компилятор game Python или полная поддержка Python 3.7.
- Обязательная интеграция с Sims 4 Studio.
- Поставляемые XML, STBL, package или иные извлеченные данные EA.

## 2. Слои и направление зависимостей

```text
Presentation (PySide6 / Qt Widgets)
              |
              v
Application services
              |
       +------+------+
       v             v
Domain        Ports / interfaces
       ^             ^
       |             |
Storage adapters   Sims 4 / build adapters
JSON, SQLite       XML, STBL, Resource Key, DBPF
```

Правила:

1. Presentation знает application services и DTO для отображения, но не форматы PACKAGE.
2. Application координирует загрузку, сохранение, проверку и сборку; он не содержит Qt-кода.
3. Domain содержит типизированные модели, ID, Resource Key и правила связей без зависимости от UI и DBPF.
4. Storage сохраняет переносимый проект в JSON и индексирует общие локальные сведения через SQLite.
5. Sims 4 adapters изолируют известные форматы. Каждый формат имеет отдельные encoder/decoder и fixtures; Combined Tuning может быть XML или DATA, SimData — отдельный DATA-ресурс.
6. Validation возвращает сообщения `Error`, `Warning`, `Info` со стабильной ссылкой на элемент/ресурс.
7. Экспорт — отдельный pipeline: snapshot проекта → validate → генераторы ресурсов → package adapter → повторное чтение/проверка результата.

## 3. Предлагаемые модули

```text
app/                  Qt main window, navigation, panels, theme
application/          project, element, relationship, validation, export services
domain/               Project, Trait, Buff, ResourceKey, relationships, localization
storage/              JSON project repository, SQLite index, backups
sims4/
  tuning/             verified tuning abstractions and serializers
  strings/            verified STBL model and serializer
  simdata/            typed SimData schema/resource adapter
  resources/          TGI identifiers and local resource catalog
  dbpf/               selected, tested package adapter; currently undecided
validators/           project, reference, XML and resource validation
editors/              Trait, Buff, XML and STBL UI modules
tests/                unit tests and sanitized/local fixtures
docs/                 research, architecture and roadmap
worklog/              dated record of completed user requests
```

Создавать только каталоги/модули, которые начинают содержать реальную функциональность. Архитектура допускает дополнительные типы элементов без универсальной модели с десятками optional полей.

Текущий реализованный минимум: `app` запускает приложение; `presentation` содержит главное окно, `TraitEditor`, отдельный `IconBrowserDialog` и Qt worker импорта; `application` — project/Trait services, потоковый HTML importer и `IconCatalogService`; `domain` — Project, typed Trait и модели локального каталога; `storage` — переносимый JSON repository и отдельный SQLite icon-catalog repository с локальным file cache. Игровые adapters остаются целевыми компонентами, а не утверждением об уже существующем функционале.

### Локальный каталог иконок

Импорт HTML инициируется пользователем. Parser не запускает сценарии и не делает сетевых запросов, ограничивает размер файла, markup token, число карточек и накопленный текст карточки. Каждая карточка обрабатывается отдельно; принимаются только встроенные PNG data URLs с валидной Base64/PNG-структурой и ограниченными размерами изображения. Неполные, поврежденные, некорректные по TGI и неподдержанные записи отражаются в `skipped_by_reason`.

`IconCatalogService` преобразует только проверенные карточки в отдельные локальные записи. `IconCatalogRepository` хранит 64-битный Instance как 16-значную hex-строку (не SQLite signed INTEGER), source ID, pack identifier, source texture metadata и пути к content-addressed PNG/thumbnail cache. База и cache размещаются в app-data, вне переносимого project JSON; общий cache ограничен 512 MiB. Импорт транзакционный, повторный импорт того же canonical source обновляет существующие записи по source ID + TGI.

`IconBrowserDialog` загружает страницы по 60 записей и миниатюры только видимой страницы. Он позволяет искать по имени/TGI, фильтровать по pack identifier, просматривать preview и подтверждать выбор записи. Trait Editor хранит подтвержденный выбор как отдельный `IconCatalogReference` с source ID, TGI и metadata; запись не копирует изображение каталога в проект, не заполняет `Trait.resource_key` и не является доказательством валидности Trait tuning. На другом компьютере для preview потребуется соответствующий локальный каталог.

## 4. Основные контракты данных

### Проект

Реализованная schema version 3 содержит `schema_version`, `project_id`, `name`, `description`, `created_at`, `updated_at` и typed `elements` (по умолчанию пустой список). Явные последовательные миграции поддерживают schema v1→v2→v3; неизвестные legacy elements и прежние localization values сохраняются. Миграция v2→v3 добавляет необязательное поле catalog reference, не переписывая существующее содержимое элемента. Не подтвержденные игровые настройки не добавлены. Переносимый JSON не требует SQLite.

Фактическая структура проекта:

```text
<project>/
  project.json
  assets/
    icons/<sha256>.<validated-extension>
  .s4mc/
    backups/
```

Элементы сериализуются в `project.json`; отдельные JSON-файлы ресурсов и exports пока не создаются. Проектные пользовательские изображения копируются в `assets/icons/`; SQLite-индекс и кэш Icon Catalog остаются в app-data вне папки проекта. Для Save As копируются только упомянутые в модели project icon assets.

### Элементы и связи

- Каждый тип имеет собственную Pydantic-модель и схему сериализации.
- Внутренние ID независимы от отображаемых имен и игровых Resource Keys.
- Реализован `Trait`: project UUID, authoring name, internal name, description, карта локализованных name/description, optional project-relative icon path либо отдельный `IconCatalogReference`, optional typed TGI и пустой tuning container. Пользовательское изображение проверяется техническими пределами, копируется в `assets/icons/` под SHA-256 именем; один лишь переименованный файл не перезаписывает другое содержимое. Эти лимиты не являются доказанными game-export правилами. Старые абсолютные icon paths сохраняются при миграции как legacy references; редактор предупреждает об их внешней природе, а если файл недоступен — явно сообщает, что изображение не найдено. Для переносимости файл нужно повторно импортировать. Catalog reference содержит отдельный TGI и provenance metadata, но не присваивает Trait game TGI. `GameResourceKey` хранит uint32 type/group и uint64 instance; ключ автоматически не генерируется и не назначается.
- UI предлагает locale codes `en_US` и `ru_RU`, которые подтверждены только доступными локальными STBL examples; это не полный или окончательный перечень Sims 4 locales. Неизвестные коды существующих проектов сохраняются и отображаются как unverified. Код языка хранится в модели, независимо от языка интерфейса S4MC.
- Локальные исследования подтвердили для `trait_Savant` существование `display_name` и `trait_description` STBL labels и Trait→Buff `buff_type` reference. Это не задаёт универсальную схему tuning; `buff_type` и генерация STBL пока не входят в Trait model/editor.
- Legacy элементы, прочитанные из schema v1, сохраняются в явной opaque-модели и не выдаются за редактируемый Trait.
- Trait → Buff и прочие связи хранятся ID-ами, проверяются отдельным сервисом и не дублируют вложенные объекты.
- Удаление используемого элемента требует обнаружить ссылки до удаления; автоматическое исправление ссылок запрещено без явного правила миграции.
- Импорт неизвестных данных должен давать ошибку или warning с путем, а не незаметно отбрасывать поля.

### Resource Key и локализация

Логическое значение Resource Key — типизированный кортеж `type:uint32`, `group:uint32`, `instance:uint64`; для DBPF-поля эти ширины подтверждены локальными индексами. Для отдельных tuning из Combined Tuning тип выводится по имени `<R>`, group совпадает с group контейнера, а instance берется из `s` записи. Источники Mod Constructor и S4CL описывают разные FNV32/FNV64/high-bit правила; выборки из пяти сторонних mod PACKAGE также дали смешанные результаты. Instance ID generation, salt/seed convention, override precedence и collision handling не подтверждены; до этого генератор не реализовывать.

STBL v5 подтвержден на локальных English/Russian ресурсах: ключ строки — uint32, значение — UTF-8. Локаль задается отдельным STBL Resource Key; внутренний ключ проекта не должен зависеть от перевода. В интерфейсе пока доступны только проверенные примеры `en_US` и `ru_RU`; перечень неполный, а старые неизвестные locale codes сохраняются. Реализованный payload codec не читает DBPF и не определяет locale самостоятельно.

Combined Tuning — контейнер с отдельными tuning-записями под `<R n="trait">`/`<R n="buff">`; shared `<r x>` ссылаются на узлы `<g>`, а `T` может содержать значения/ID других tuning, например `buff_type`. Экспорт должен строить явный граф ресурсов и не трактовать все ссылки как вложенные объекты. DeltaBuild согласуется с patch overlay над FullBuild, но реальный runtime load order остается гипотезой до проверки в игре; каталог обязан сохранять source/provenance для каждого конфликтующего TGI. SimData — отдельный `DATA` ресурс со схемой полей. Для пользовательских Trait/Buff экспорт парного SimData рекомендуется как безопасная политика; его обязательность для runtime пока не доказана.

### Состояние ручного tuning

XML-resource хранит исходный текст, его происхождение, привязанный элемент и edit state (`managed`, `custom`, `hybrid`). Визуальный редактор не должен уничтожать незнакомые XML-узлы/атрибуты. Перезапись оригинального пользовательского XML — только после сравнения/предпросмотра и явного подтверждения. До поддержки round-trip неизвестный XML остаётся пользовательским текстом без автоматического изменения.

## 5. Интерфейсы сервисов

Реализованные application-level use cases:

- `ProjectService`: create/open/save, проектные метаданные, версионирование, backups и Save As для referenced project assets.
- `ProjectAssetService`: проверка пользовательских raster images и управление project-relative assets.
- `TraitService`: добавить, обновить и удалить typed Trait внутри `Project`.
- `IconCatalogService`: импортировать HTML-каталог, искать записи, перечислять packs и выдавать пути к локальным изображениям.

Будущие application-level контракты:

- `ElementService`: общие сценарии нескольких типов, если они понадобятся поверх отдельных use cases.
- `BuffService` / `RelationshipService`: Buff и Trait→Buff references после подтверждения моделей и правил.
- `RelationshipService`: add/remove/query references и проверка целостности.
- `ValidationService`: объединение доменных и форматных diagnostics.
- `ExportService`: собрать snapshot, прервать export при blocking errors, вернуть отчет о выходных файлах.

Форматные порты должны быть узкими и заменяемыми:

- `TuningSerializer`: typed resource ↔ XML text только для проверенных типов.
- `StblSerializer`: localization model ↔ STBL bytes после проверки формата.
- `SimDataReader`: typed SimData schema/resource inspection; SimData writer включать в export для связанного Trait/Buff, пока runtime-тест не подтвердит, что он не требуется.
- `PackageWriter`: add resources, write package, reopen/read back. S4TK 0.6.14 прошел воспроизводимый read/write/read на FullBuild, DeltaBuild и двух user-mod PACKAGE на macOS, сохранил TGI/проверенные unknown payload и стабильно сериализовал повторные outputs. Hardened research runner имеет preflight/resource budgets, single input snapshot, canonical output path и worker timeout; clean install проверен, `npm audit` — 0 vulnerabilities. Это не подтверждает все known resources; DATA Combined Tuning нормализуется в XML и проверен только по повторному hash нормализованного DOM, а не как lossless binary conversion. Windows не тестировалась, OS-level RSS isolation и license notice review остаются нерешенными, in-game validation отсутствует; поэтому DBPF integration остается заблокированной. Эти вопросы не блокируют общий форматонезависимый core.
- `IconCatalogRepository`: локальная SQLite база и ограниченный PNG cache для пользовательского HTML-каталога; каталог отделен от проекта и не входит в PACKAGE/export pipeline.

Ошибки не маскируются. Сервис возвращает diagnostics либо поднимает типизированную ошибку, а UI показывает ее пользователю. «Успешная» заглушка или пустой PACKAGE недопустимы.

## 6. Валидация и сборка

Предлагаемые уровни:

1. **Project:** JSON декодируется; версия поддерживается; внутренние ID уникальны.
2. **Domain:** типы и ограничения собственных моделей, существование ссылок.
3. **XML:** well-formed parsing, сохранение исходника и unknown constructs; схема только при наличии доказанной схемы.
4. **Game data:** Resource Key, Tuning и DLC совместимость по проверенной локальной библиотеке и версии игры.
5. **Build:** отсутствие ошибок блокирует генерацию; диагностики включают ID ресурса и путь к модели.
6. **Package:** writer создает файл; reader открывает обратно; TGI/resource count/payload соответствуют ожидаемым; дополнительная проверка внешним инструментом и игрой.

До этапа 4/6 успешный общий unit test не является доказательством загружаемости мода в игре.

## 7. Стек и целевые платформы

- Python 3.12 — кандидат для самого приложения.
- PySide6 + Qt Widgets — кандидат GUI; архитектура сохраняет UI независимым от движка.
- Pydantic v2 — typed project/resource models.
- JSON — переносимый проект; SQLite — индексы/настройки, не единственная база проекта.
- Стандартная библиотека — JSON, SQLite, zipfile, logging и базовая файловая работа.
- lxml и Pillow — использовать после проверки версии, wheels и лицензий.
- pytest — тесты моделей, фикстур и format round-trip.
- PyInstaller — кандидат для выпуска, после проверки раздельной сборки на macOS и Windows.
- Python приложения и interpreter игры должны быть изолированы; Python для TS4SCRIPT не выбран до проверки текущей игры и отдельного решения по скриптам.

Разработка и повседневные проверки начинаются на macOS. До near-final стадии Windows-specific install/build/test не являются gate-ом для последовательного развития core и UI, но проект должен сохранять переносимость и избегать macOS-only интерфейсов. Перед выпуском обязательны чистая Windows-сборка, locked dependency install, тесты и smoke test наряду с macOS-проверкой. Для каждого target фиксируются версия Python, архитектура, lockfile, Qt plugins и воспроизводимый build command. Windows совместимость S4TK на текущем этапе не подтверждена.

## 8. Безопасность данных и лицензирование

- Игровая установка всегда источник только для локального, инициированного пользователем чтения; никаких upload/telemetry и включения game assets в общий каталог.
- Локальный индекс содержит метаданные/ссылки и путь к локальному ресурсу; извлеченные bytes сохраняются по локальной политике пользователя.
- S4S вызывается только как пользовательский внешний инструмент после отдельного документирования; никаких предположений о API.
- Каждая зависимость требует закрепленной версии, официального license text и решения о bundled/dynamic distribution.
- Не импортировать чужие схемы, примеры tuning, изображения или DLL, если лицензия не дает четкого права.
- Библиотека ресурсов и исходный код приложения — отдельные сущности с версиями и разными правилами распространения.
- PACKAGE — недоверенный ввод: production parser/export worker должен иметь OS-level memory/process limits и hard timeout, лимиты входного/распакованного размера и числа ресурсов, строгую проверку DBPF index/resource bounds, canonical output path validation и отказ от symlink escape. Исследовательский runner реализует проектные preflight/resource limits, timeout и canonical path checks, но не OS-level RSS isolation и не является sandbox-ом; его пороги не считаются универсальным стандартом.

## 9. Критерий готовности архитектуры к MVP

Project bootstrap и минимальный Trait create/edit/delete/save/reopen flow подтверждены Qt integration tests на macOS ARM64. Это не означает готовность игрового export pipeline. Общие критерии готовности MVP остаются:

- модели проекта и ID имеют тесты сериализации/десериализации;
- отношения Trait/Buff разрешаются стабильными ID и диагностируют отсутствующие ссылки;
- пользовательский XML сохраняется round-trip без потери unknown content в пределах реализованного режима;
- проверенные fixtures с указанием game build доступны для тестов;
- сериализаторы STBL/Resource Key имеют контрольные fixtures и доказанную совместимость;
- выбранный DBPF writer имеет проверенную лицензию и проходит read-back tests, а созданный пакет проверен S4S и в игре;
- macOS и Windows сборки запускаются на чистом окружении.

## 10. История архитектурных решений

| Решение | Состояние | Причина |
|---|---|---|
| Минимальное portable project bootstrap | Реализован | Python 3.12, Pydantic Project schema v3, JSON repository с последовательными migrations v1→v3, legacy payload preservation, atomic save/backup и PySide6 New/Open/Save; Windows еще не проверялась. |
| Trait domain model/editor | Реализован на подтвержденном authoring scope | Typed Trait, уникальный project element UUID, locale-code localization, relative user image asset или separate catalog reference, optional TGI и пустой tuning; игровые ID, STBL и XML не генерируются. |
| Trait save and image UX | Реализован | Save Trait коммитит draft в модель проекта; Save Project/Save As сохраняет JSON. Dirty/invalid drafts участвуют в close prompt. Пользовательские изображения валидируются и копируются, catalog reference сохраняет metadata отдельно; PACKAGE export не реализован. |
| Модели отдельных типов и application services | Принято | Соответствует ТЗ и сохраняет независимость от GUI/форматов. |
| Проект в JSON, SQLite только для индекса/настроек | Принято | Проект переносим между компьютерами. |
| Сначала локальное подтверждение игровых форматов | Принято | Общедоступных материалов недостаточно для безопасной генерации. |
| STBL v5 payload reader/writer | Реализован и unit-tested | Заголовок, UTF-8, длины и ключи подтверждены на локальных English/Russian ресурсах; пакетная компрессия отделена. |
| Combined Tuning XML/DATA reader | Исследовано | FullBuild XML и DeltaBuild DATA представлены одним TGI; Delta как patch overlay — рабочая гипотеза без runtime-подтверждения. |
| SimData export policy | Рекомендация принята | Все локальные Trait/Buff из Delta Combined Tuning имеют парный SimData; экспортировать его, пока не доказана возможность безопасно опустить. |
| Выбор библиотеки DBPF/PACKAGE | S4TK — исследовательский кандидат, интеграция заблокирована | macOS round-trip прошел на FullBuild/DeltaBuild и двух user-mod пакетах; неизвестные payload/TGI сохранены, но не все known codecs проверены. Delta DATA стабильно читается после нормализации в XML, но бинарные поля и исходный encoding не гарантированы. Windows, memory/input controls, npm compatibility, license review и проверка в игре остаются gates для package integration, не для общего core. |
| Порядок платформ | macOS-first, Windows mandatory before release | Core, UI и интеграционные итерации идут на macOS; Windows install/build/test выполняются на near-final версии после macOS validation и остаются обязательным release gate. |
| Legacy project elements | Opaque preservation during schema v1→v3 | Старые нераспознанные элементы не теряются при последовательной миграции и не отображаются как Trait. |
| XML unknown-node round-trip | Открыто для реализации | Нельзя допустить потери пользовательских конструкций. |
| Поддерживаемая версия игрового Python | Открыто | ТЗ указывает 3.7, но актуальная версия runtime не проверена. |
