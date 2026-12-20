# Журнал работ — техническая проверка STBL, S4TK и Resource Keys

> Снимок завершения предыдущего исследовательского этапа. Более поздние
> выводы о DATA→XML сохранности, npm audit, runner safety и macOS-first
> последовательности приведены в [контрольной проверке](./2026-12-20-control-review.md);
> последующая hardening работа записана в [security remediation](./2026-12-20-security-remediation.md).

- **Дата:** 20 декабря 2026
- **Объем:** завершить исследовательские проверки без GUI, моделей приложения, редакторов и генераторов.
- **Исходный build игры:** The Sims 4 `1.130.87.1220`.
- **Provenance:** оригинальные ресурсы читались только из игровых PACKAGE; дополнительные примеры — отдельные сторонние PACKAGE из `Documents/Electronic Arts/The Sims 4/Mods`. Источники не смешивались. Игровые файлы и Mods не изменялись.

## STBL tests

- `tests/test_stbl.py`: 11 unit tests проходят.
- Добавлены негативные проверки: truncated file header, ненулевые reserved bytes, unsupported internal compression, несовпадение `string_length`, неверное количество записей и malformed entry headers/values.
- Позитивные тесты покрывают пустые строки, максимальную UTF-8 длину `0xFFFF` для ASCII/Unicode, отказ для `0x10000`, format tokens как непрозрачный текст и повторный parse/serialize.
- Формат сериализации и `sims4/strings/stbl.py` не менялись этим этапом.

## S4TK воспроизводимые round-trip tests

Добавлены `research/s4tk/validate-package.cjs`, `package.json`, `package-lock.json`, `.gitignore` и README. Runner закрепляет `@s4tk/models` 0.6.14 и `@s4tk/compression` 0.2.0; принимает один `.package` за запуск, явно требует provenance `game` или `user-mod`, запрещает `.ts4script`, проверяет TGI, raw compressed payload, ограниченные известные типы, Combined Tuning DOM, память, output hash и повторную сериализацию. Выходы создаются вне оригинальных source roots. Game/mod payload в репозиторий не сохраняются.

Испытательная среда — macOS ARM64, Node 22.14.0. `npm ci` по lockfile установил 46 package без native artifacts, OS/CPU restrictions или install scripts в исследованном dependency tree.

| Источник и provenance | Вход | Результат |
|---|---:|---|
| `SimulationFullBuild0.package` — original game | 59 820 ресурсов, 42 739 raw/unknown | TGI и все raw compressed payload совпали после двух циклов. Output 24 296 997 bytes; два outputs byte-identical. Combined XML: 84 группы, 20 351 tuning, 141 Trait, 1 787 Buff. |
| `SimulationDeltaBuild0.package` — original game | 132 250 ресурсов, 91 573 raw/unknown | TGI и все raw compressed payload совпали после двух циклов. Output 66 519 201 bytes; два outputs byte-identical. Combined input — DATA v`0x0101`, S4TK записывает XML. 122 группы, 47 198 tuning, 695 Trait, 4 695 Buff. |
| User-mod PACKAGE A — third-party mod, отдельно от игры | 51 ресурс: 29 XML, 4 SimData, 18 STBL | TGI/type counts и выбранные known probes стабильны; два outputs byte-identical между собой и с input; unknown raw ресурсов нет. |
| User-mod PACKAGE B — third-party mod, отдельно от игры | 184 ресурса: 34 XML, 16 SimData, 126 STBL, 7 DDS, 1 raw/unknown | TGI, raw compressed payload и выбранные known probes стабильны; два outputs byte-identical между собой и с input. |

Known-resource verification проверяет лишь один resource каждого распознанного класса, а не все ресурсы этого класса. Побайтовое совпадение всего input/output PACKAGE не требуется и не достигнуто на FullBuild/DeltaBuild; размеры изменились при сериализации. Для двух протестированных user-mod PACKAGE runner сообщил input/output byte identity; это диагностическое поле, его совпадение не является требованием runner-а.

FullBuild checkpoint RSS достигал около 1.22 GiB в повторном прогоне. DeltaBuild checkpoints достигали ~1.45 GiB RSS; при повторном чтении использовано до ~2.53 GiB V8 heap. Предыдущий эксперимент с eager `toTuning()` для всех 47 198 записей Delta превысил 4 GiB heap и завершился OOM. Runner считает tuning записи непосредственно в DOM и не материализует все записи как отдельные модели.

## Windows и зависимости

- Node/npm и runner запускались только на macOS ARM64. Доступной Windows host/VM не было; `npm ci`, runtime, файловые пути, compression, memory profile и round-trip на Windows не проверялись и не могут быть подтверждены одной macOS проверкой.
- Официальная Node.js страница документирует Windows MSI, а в установленном JS dependency tree не найдено native/OS-specific modules. Это только аргументы в пользу возможности отдельного теста, не подтверждение совместимости.
- `npm audit` для закрепленного дерева: 7 advisories (1 low, 6 moderate; high/critical нет). Есть известные DoS/ReDoS issues в транзитивных пакетах; runner остается исследовательским, не следует подавать ему произвольные недоверенные PACKAGE.
- Два transitive package manifest не имеют поля `license`, но отдельные LICENSE files прочитаны и содержат MIT. Перед распространением остаются legal notice review и security review; dependency tree не готов к shipping.

## Resource Keys: источники и наблюдения

- Mod Constructor `FNVHasher.cs` реализует FNV-1 для lowercased ASCII, FNV32/FNV64 варианты; `highBit` ставит старший бит через OR, это не отдельный salt. В S4CL helper-е есть `seed` с default FNV offset basis и обработка lowercase UTF-8; это параметр начального hash state, не подтверждение per-mod salt.
- Mod Constructor `ElementTuning.cs` строит name из project ID и user-facing ID, опционально добавляет suffix, генерирует FNV32/high-bit key и допускает explicit `InstanceKeyOverride`; текст UI связывает override с default replacements.
- S4CL guidance обычно указывает FNV64, но определенные Trait/relationship/string keys требуют FNV32; разные guides расходятся в списке таких tuning и рекомендуют отключать high-bit для custom Trait/Buff. Рекомендации и инструменты не дают единой спецификации.
- На пяти third-party mod PACKAGE были агрегированы 287 tuning XML nodes: TGI instance совпал с XML `s` во всех 287. В трех package одной creator-family 98/99 IDs совпали с FNV32+high-bit; в одном package 154/154 совпали с FNV64+high-bit; в другом из 34 nodes 29 совпали с FNV32+high-bit и 5 — с FNV64+high-bit. Это выборка сторонних модов, не доказательство универсального правила.
- Mods folder был отдельно инвентаризирован: 1 904 `.package` и 88 `.ts4script`. TS4SCRIPT не открывались, не читались и не запускались; только отдельные PACKAGE использовались как дополнительные структурные примеры.
- Salt, единый алгоритм per tuning type, runtime override precedence и automatic collision handling не подтверждены. Instance ID generator не реализован.

## Подтверждения и оставшиеся блокеры

### Экспериментально подтверждено

- Оригинальные FullBuild/DeltaBuild read-only fixtures, тесты STBL, перечисленные S4TK round-trip и агрегированные mod hash observations на данной macOS среде.
- TGI/raw unknown payload сохранены в перечисленных PACKAGE; Combined DATA нормализуется в XML при сериализации; повторные outputs стабильны.
- Пользовательские моды использовались только как дополнительный источник и никогда не подменяли оригинальные игровые resources.

### Только документация/исходники

- Node.js имеет официальный Windows installer; исследованный JS dependency tree не содержит OS/CPU restrictions/native packages.
- FNV-1/high-bit/override поведение относится к реализации Mod Constructor; правила FNV32/FNV64 и high-bit — рекомендации S4CL.
- Mod Constructor и community guides включают SimData в custom Trait/Buff authoring workflow; это не доказывает обязательность в runtime игры.

### Гипотезы/не подтверждено

- DeltaBuild вероятно патчит FullBuild, но реальный load order игры не проверен.
- Пользовательский Trait/Buff должен экспортировать парный SimData как безопасная рекомендация; runtime failure без него не воспроизведен.
- Candidate hash schemes и high-bit patterns не являются общей спецификацией; collisions/override resolution не установлены.
- Windows совместимость, полный known-resource round-trip, production suitability S4TK и валидность output в S4S/игре не подтверждены.

### Условия до начала полноценной реализации

1. Выполнить locked install и воспроизводимый runner на реальной Windows-среде.
2. Разобрать npm audit findings и транзитивные license notices; решить Node/Python integration и приемлемую память.
3. Проверить read/write семантику остальных игровых codecs и созданный PACKAGE в Sims 4 Studio и игре.
4. Подтвердить Delta precedence и SimData policy в runtime.
5. Подтвердить per-type ID algorithms, overrides и collision diagnostics на достаточных независимых fixtures.

До закрытия этих условий не начинать GUI, модели приложения, Trait/Buff editors, ID generator или production PACKAGE generator.

## Финальная валидация

- `python3 -m unittest discover -s tests -v` — 11 tests passed.
- Pylance syntax check для `tests/test_stbl.py` — ошибок нет.
- `node --check research/s4tk/validate-package.cjs` — успешно.
- `npm ci --prefix research/s4tk` — успешно по lockfile; npm сообщил те же 7 audit findings.
- Проверены локальные Markdown-ссылки в семи обновленных документах; `git diff --check` прошел.

## Актуализация — контроль сохранности и macOS-first

- DATA→XML подтверждена как стабильное представление DOM после двух повторных циклов, а не lossless conversion. Не доказано сохранение binary layout, полей вне XML DOM и комментариев без comment map.
- npm audit ранее сообщил 7 affected package entries (1 low, 6 moderate) по трем уникальным upstream advisories. Конкретные версии, severity, fixes, runner reachability и совместимость обновления перечислены в `docs/TECHNICAL_RESEARCH.md`. Зависимости не обновлялись. В текущей shell-среде `node`/`npm` отсутствуют, поэтому audit не повторялся.
- Исследовательский runner — не sandbox; у него нет пределов input/decompressed size, resource count, compression ratio, CPU или RSS. Риски symlink path escape, duplicate input read/TOCTOU, неполной DBPF index validation и Node 18.0–18.15 guard mismatch записаны отдельно.
- STBL suite по-прежнему включает 11 тестов. Негативная проверка truncated entry header исправлена так, чтобы пройти preliminary count check и фактически упасть на header второй записи; точные error messages проверяются там, где сценарии позволяют. `python3 -m unittest discover -s tests -v` — 11/11 pass.
- Windows не тестировалась и не объявляется совместимой. Roadmap требует Windows clean install/test/build/smoke test на near-final версии после прохождения macOS проверки.
- Начало общего format-independent core на macOS больше не блокируется исследовательскими вопросами. Нерешенные DBPF, Resource Key, SimData и runtime вопросы блокируют только соответствующие генераторы/export adapters; core в рамках этой контрольной записи не создавался.
