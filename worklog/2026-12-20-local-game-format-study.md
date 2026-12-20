# Журнал работ — локальные игровые форматы и STBL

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

## Осталось

- Сравнить DBPF writers по записи, неизвестным ресурсам, компрессии, macOS/Windows и лицензиям; Sims4Tools/s4pe GPLv3 не является автоматически подходящей зависимостью.
- Реализовать/проверить чтение Combined Tuning `DATA` и разрешение package overrides.
- Установить, требуется ли SimData для новых пользовательских Trait/Buff.
- Проверить генерацию новых instance IDs, DLC-зависимости и результат в Sims 4 Studio/игре до объявления экспорта готовым.
