# Журнал работ — контроль S4TK, STBL и macOS-first roadmap

> Исторический снимок до защитной доработки S4TK runner-а. Актуальный статус,
> обновленные зависимости и результаты повторной проверки приведены в
> [журнале security remediation](./2026-12-20-security-remediation.md).

- **Дата:** 20 декабря 2026
- **Область:** контроль DATA→XML сохранности, npm audit, runner safety, негативные STBL тесты и порядок платформ.
- **Ограничения:** не создавались GUI, модели приложения, редакторы, генераторы игровых ресурсов или ID. Зависимости не обновлялись. Исходные game PACKAGE и пользовательские Mods не изменялись.
- **Состояние репозитория в начале:** `main` на `5a76862`; единственная локальная правка была в `tests/test_stbl.py`.

## Combined Tuning DATA → XML

- Для DeltaBuild `DATA v0x0101` S4TK создает XML DOM и записывает Combined Tuning как XML.
- Runner сравнивает normalized XML hash, группу и tuning counts исходной S4TK-модели с результатом после `write → read`, а затем после второго цикла.
- На проверенном ресурсе hash DOM/структурные счетчики остаются стабильными; TGI сохраняется и повторные PACKAGE сериализуются одинаково.
- Эта проверка подтверждает повторную читаемость и стабильность **представленного DOM**, но не доказывает lossless conversion. Исходное binary layout/encoding не восстанавливается; данные вне XML representation не покрыты сравнением. Комментарии также зависят от отдельной `commentMap`, которой runner не передает.
- Следовательно, нельзя гарантировать сохранение каждого известного/неизвестного DATA поля или называть нормализацию lossless. Upstream fixtures показывают отдельные успешные примеры, но не закрывают все локальные структуры.

## npm audit и безопасность runner-а

- Предыдущий audit закрепленного S4TK lockfile сообщил 7 affected package entries (1 low, 6 moderate; без high/critical), представляющих каскадные зависимости от трех GHSA advisories.
- fast-xml-parser advisory paths связаны с `stopNodes` или явной XML validation. Просмотренный `@s4tk/xml-dom@0.2.6` вызывает `parser.parse(xml)` без validation flag/`stopNodes`, поэтому именно эти ветви не достигались подтвержденным runner parsing call path.
- file-type ASF infinite-loop advisory относится к transitively included image/Jimp chain. Runner не вызывает `file-type` явно; достижимость при всех вариантах image parsing отдельно не доказана.
- Исправления upstream требуют major upgrades (fast-xml-parser 5.12.0/5.12.1, file-type 21.3.1); совместимость текущих `@s4tk` и Jimp packages не проверена. Зависимости не обновлялись; текущая команда `npm audit` не могла быть выполнена повторно, так как `node` и `npm` не установлены в shell-среде.
- Runner — standalone CLI, не OS sandbox. Нет caps для входных bytes, числа ресурсов, decompressed aggregate, compression ratio, CPU и RSS. Delta использовала около 2.5 GiB V8 heap; прежняя eager extraction завершилась OOM выше 4 GiB.
- TS4SCRIPT не исполняется; runner только ограничивает extension. Найдены риски неполной DBPF index validation, lexical-only output path containment при symlink parent, повторного чтения source (TOCTOU) и Node version guard, который допускает `18.0–18.15` при заявленном `>=18.16.0`.
- В техническое исследование добавлены предложения по process isolation, size/resource limits, memory/time caps, строгой проверке индексов, единому input snapshot и canonical output path. Это proposals для будущей интеграции, не доказанный DBPF standard.

## STBL tests

Все 11 тестов перечислены с конкретными сценариями в `docs/TECHNICAL_RESEARCH.md`. В этом этапе улучшена точность негативных assertions:

- Обрезанный entry header теперь сконструирован так, чтобы пройти preliminary count check, успешно прочитать первую запись и оборвать header второй; до изменения проверка останавливалась раньше на неверном count.
- Ошибки для версии, flags, truncated entry header, trailing bytes, invalid UTF-8, duplicate key и чрезмерной длины строки проверяются через конкретные сообщения `STBLFormatError`.
- Остальные отрицательные проверки точно мутируют reserved bytes, internal compression flag, aggregate string length и entry count.
- Формат сериализации `sims4/strings/stbl.py` не менялся.

**Проверка:** `python3 -m unittest discover -s tests -v` — все 11 тестов проходят. `git diff --check` прошел после изменения тестов.

## Платформенный план и ограничения реализации

- Roadmap переведен на macOS-first: общий core, UI и повседневные проверки развиваются на Mac.
- Windows остается обязательной платформой до выпуска: на near-final сборке, уже проверенной на macOS, выполняются чистая установка зависимостей, все тесты, build и smoke test; исправления сначала проверяются на Mac и затем повторно на Windows.
- Windows среды в текущем исследовании нет. S4TK/Node/npm/runner на Windows не запускались; совместимость не подтверждена.
- Закрытие документации позволяет начать следующий этап общего format-independent project core на macOS. Нерешенные ID, SimData, Delta precedence и DBPF вопросы блокируют только соответствующие генераторы/export adapters. Этот журнал не означает, что core уже начат.

## Документация

Обновлены [TECHNICAL_RESEARCH.md](../docs/TECHNICAL_RESEARCH.md), [ARCHITECTURE.md](../docs/ARCHITECTURE.md), [DEVELOPMENT_ROADMAP.md](../docs/DEVELOPMENT_ROADMAP.md) и описание runner-а в `research/s4tk/README.md`. Сохранены ранние worklog записи; исторические статусы обозначены как исторические, а актуальный статус закреплен в этом отдельном журнале.
