# Журнал работ — локальные игровые форматы и STBL

> Историческая запись этапа исследования. Оригинальные игровые PACKAGE и Mods
> использовались только для чтения; более поздние результаты S4TK, npm audit,
> безопасности runner-а и macOS-first roadmap уточнены в
> [контрольной проверке](./2026-12-20-control-review.md).

- **Дата:** 20 декабря 2026
- **Запрос:** определить версию локальной игры, изучить оригинальные Trait, Buff, STBL и SimData; не менять файлы игры; начать реализацию после проверки формата.
- **Проверенный game build:** `1.130.87.1220`.
- **Пути установки:** `/Applications/EA Games/The Sims 4.app` и `~/Documents/Electronic Arts/The Sims 4`.

## Что проверено

- `GameVersion.txt` совпадает с `packversion` из `Contents/Delta/EP21/Version.ini`.
- Заголовки/индексы DBPF и выбранные payload в `Contents/Data/Simulation`, `Contents/Data/Client` и `Contents/Delta` читались локально. Файлы установки, пользовательские Mods и сохранения не менялись; извлеченные bytes не сохранялись.
- В `SimulationFullBuild0.package` найден Combined Tuning `62E94D38:00000000:F1352E740C4710BA` с XML-представлением `<combined>`. В `SimulationDeltaBuild0.package` тот же TGI содержит `DATA` v`0x101`; reader должен учитывать оба представления и не предполагать, что все tuning — отдельные XML-файлы.
- Выбрана связанная пара:
  - Trait `trait_Savant`, class `Trait`, instance `39880` (`0x9BC8`), type `0xCB5FDDC7`.
  - Buff `Buff_Trait_Savant`, class `Buff`, instance `39879` (`0x9BC7`), type `0x6017E896`.
  - Trait содержит `<L n="buffs"><U><T n="buff_type">39879</T></U></L>`, что сопоставляется с `s="39879"` Buff-записи.
- У пары найдены отдельные SimData:
  - Trait: `545AC67A:005FDD0C:0000000000009BC8`.
  - Buff: `545AC67A:0017E8F6:0000000000009BC7`.
  - SimData использует DATA v`0x101` и типизированные схемы; обязательность его включения в пользовательские mods пока не установлена.
- Локализация подтверждена в English и Russian STBL:
  - Trait keys: `display_name=0x1C036383`, `trait_description=0x974013BD`.
  - Buff keys: `buff_name=0xD3173493`, `buff_description=0x3B86D83C`.
  - Все четыре ключа присутствуют в обеих таблицах. Тексты EA не копировались в журнал или репозиторий.
- English STBL key: `220557DA:00000000:0054935F2685AD48`; Russian STBL key: `220557DA:00000000:1254935F2685AD48`.
- Подтвержден STBL v5 payload: `STBL`, версия `5`, UTF-8, uint32 key, uint16 длина строки. У локального English STBL — 58 467 уникальных записей; flags/reserved нулевые. Поле общей длины равно сумме UTF-8 byte lengths плюс один байт на запись.
- Исправлено прежнее утверждение о Sims4Tools: репозиторий содержит текст GNU GPL v3 в `s4pi/gpl-3.0.txt`; в [TECHNICAL_RESEARCH.md](../docs/TECHNICAL_RESEARCH.md) это отражено.

## Реализация

- Добавлен `sims4/strings/stbl.py`: парсер и сериализатор несжатой полезной нагрузки STBL v5, независимые от DBPF. Неподдерживаемые версии, флаги, дублирующиеся keys, некорректный UTF-8, неверные длины и поврежденные записи дают явную ошибку.
- Добавлен `tests/test_stbl.py`: синтетический round-trip с UTF-8 и пустой строкой, проверки заголовка/флагов и ошибки входных данных.
- Извлеченные оригинальные payload, тексты EA и бинарные fixtures в репозиторий не добавлялись.

## Проверки

- `python3 -m unittest discover -s tests -v` — 3 теста прошли.
- Дополнительно reader был вызван in-memory на English и Russian STBL из локальной установки: распознано по 58 467 записей, все 4 выбранных localization keys найдены; уникальность ключей подтверждена.
- `git diff --check` прошел после включения этого журнала.
- Игровой runtime, экспорт PACKAGE и полноценный Combined Tuning DATA/XML round-trip не запускались и не подтверждены.

## Осталось после первого этапа

- Подтвердить S4TK на Windows и проверить его сериализацию известных ресурсов, потребление памяти и транзитивные лицензии.
- Подтвердить игровой приоритет DeltaBuild над FullBuild и поведение преобразованного Combined Tuning.
- Установить runtime-обязательность SimData для новых пользовательских Trait/Buff.
- Проверить генерацию новых instance IDs, DLC-зависимости и результат в Sims 4 Studio/игре до объявления экспорта готовым.

## Дополнение — DBPF, Combined Tuning и расширенные STBL-тесты

- **Дата:** 20 декабря 2026
- **Область:** продолжение того же исследования; локальные файлы The Sims 4 открывались только для чтения. Тестовые PACKAGE записывались только в `/tmp`.

### DBPF-кандидат и read/write/read

- Исследованы S4TK (`@s4tk/models` 0.6.14), S4Py, Sims4Tools/s4pi, s4pi-reforged и s4penguin. Наиболее перспективный исследовательский кандидат — S4TK: MIT, TypeScript/Node, фактическое сохранение неизвестных compressed payload на пакетах локальной игры. Он pre-release и не является Python dependency или production-решением.
- `SimulationFullBuild0.package`: 59 820 ресурсов, включая 42 739 unknown-type resources. Число ресурсов после round-trip совпало; все unknown compressed payload побайтно совпали. Размер изменился с 24 788 352 до 24 296 997 bytes.
- `SimulationDeltaBuild0.package`: 132 250 ресурсов, включая 91 573 unknown-type resources. Число ресурсов после round-trip совпало; все unknown compressed payload побайтно совпали. Размер изменился с 70 628 857 до 66 519 201 bytes.
- Успех касается unknown resources на двух проверенных пакетах, не гарантирует byte-identical целого PACKAGE или семантическую эквивалентность каждого известного типа. Для DeltaBuild потребовалось 4 GiB Node heap; попытка с heap по умолчанию завершилась OOM при удержании первого разобранного объекта и повторном чтении. Перед повторным чтением в успешном тесте объект был освобожден вручную.
- **Вывод:** S4TK — ведущий кандидат за интерфейсом `PackageWriter`. До интеграции остаются Node/Python архитектура, лицензии транзитивных зависимостей, Windows, память, корректность сериализации известных ресурсов и проверка результата в Sims 4 Studio/игре.

### Combined Tuning, patch priority и SimData

- Одинаковый TGI `62E94D38:00000000:F1352E740C4710BA` найден в FullBuild как XML и в DeltaBuild как распакованный `DATA` v`0x101`; S4TK переводит его в XML DOM для доступа к tuning.
- Разобранный FullBuild содержит 84 группы, 141 Trait и 1 787 Buff; DeltaBuild — 122 группы, 695 Trait и 4 695 Buff. `trait_Savant` и `Buff_Trait_Savant` есть в обоих.
- Более полный Delta вместе с его ролью patch согласуется с приоритетом Delta над FullBuild. Это **рабочая гипотеза**, не доказательство runtime load order; приложение должно хранить оба значения с provenance и не разрешать конфликт молча до игрового подтверждения.
- Для всех 695 Delta Trait и 4 695 Delta Buff найдены парные SimData в индексах ресурсов. Mod Constructor также назначает SimData handler для Trait и Buff при экспорте. Политика S4MC — рекомендовать экспорт парного SimData; строгая runtime-обязательность остается непроверенной.

### STBL-тесты

- В `tests/test_stbl.py` добавлены проверки максимальной длины `0xFFFF` UTF-8 bytes для ASCII и многобайтного Unicode, отклонения `0x10000`, непрозрачности форматных токенов (`{0}`, `%s`, `%%1$s`, `{name}`) и byte-identical `parse → serialize → parse`.
- Проверка: `python3 -m unittest tests.test_stbl -v` — 5 тестов прошли.
- Техническое исследование, архитектура и roadmap обновлены с разделением измеренных результатов и оставшихся гипотез.

## Актуализация статуса — 20 декабря 2026

- STBL suite расширен до 11 тестов, включая шесть новых негативных сценариев поврежденного заголовка/записи; формат сериализации не изменялся.
- Создан воспроизводимый S4TK runner и lockfile. Повторные macOS тесты FullBuild/DeltaBuild прошли; два user-mod PACKAGE проверены отдельно. Это не Windows-совместимость и не in-game validation.
- `Mods` инвентаризирован отдельно от оригинальных файлов игры. В исследовании использовались только отдельные `.package`; TS4SCRIPT не читались и не запускались, payload модов и игры не добавлялись в репозиторий.
- Hash исследование уточнило наличие FNV32/FNV64/high-bit вариантов и противоречивых рекомендаций; генератор ID не создавался.
- Delta precedence, обязательность SimData, Windows, полный read/write семантический round-trip и проверка S4S/игрой остаются открытыми.
- Полные измерения, provenance, ограничения, источники и блокеры записаны в [техническом журнале проверки](./2026-12-20-technical-validation.md).
