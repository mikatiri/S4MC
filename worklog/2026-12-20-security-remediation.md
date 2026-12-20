# Журнал работ — hardening S4TK research runner

- **Дата:** 20 декабря 2026
- **Основание:** выполнен выбранный пользователем вариант «Fix all issues» после security review.
- **Область:** транзитивные npm advisories, DBPF preflight, runner resource limits, file snapshot/output path, regressions.
- **Не входит:** GUI, application models, editors, game-resource generators, ID generator. Игровые PACKAGE и Mods не изменялись и не копировались в репозиторий.
- **Хост:** macOS ARM64, Node.js 22.14.0, npm 10.9.2.

## Устранение advisory findings

- Обновлен lockfile: `fast-xml-parser` override `5.12.1`, `file-type` override `21.3.2`; S4TK `@s4tk/models` остается закреплен на `0.6.14`.
- Для `@jimp/core@0.22.12` добавлен локальный `patch-package` patch: старый CommonJS `fromBuffer` заменен на dynamic import `fileTypeFromBuffer`, необходимый API для новой ESM ветки `file-type`.
- Требование Node.js поднято до `>=20.0.0`, как требует `file-type@21.3.2`; runner дополнительно проверяет фактическую версию.
- `npm ci --prefix research/s4tk` успешно применил patch; `npm audit --prefix research/s4tk` завершился с **0 vulnerabilities**.
- Проверены malformed ASF subheader в subprocess с timeout и PNG MIME detection через patched Jimp path. S4TK `fast-xml-parser` compatibility проверена повторными FullBuild/DeltaBuild round-trip. Это не исчерпывает все image codecs и возможные XML inputs.

## Runner hardening

- Добавлены лимиты: PACKAGE 512 MiB, index 150 000 entries, ресурс 128 MiB, aggregate decompression 1 GiB, compression ratio 1024:1.
- До передачи в S4TK проверяются DBPF 2.1 header, index position/count/read bounds, resource ranges/overlap, поддерживаемая compression type, declared sizes и ограниченный ZLIB decode.
- Input открывается один раз, сверяется как regular file и читается в snapshot; тот же snapshot идет worker-у через stdin. Output parent и созданный output path canonicalize-ятся; symlink escape в source root отклоняется.
- Парсинг/сериализация вынесены в child process: 15-minute timeout, Node V8 old-space cap 4 GiB. Это не OS RSS limit и не sandbox; native/external allocations и parent process не входят в V8 cap.
- Добавлены `research/s4tk/test-runner.test.cjs` и `npm test`; **20/20** тестов проходят, включая поврежденные header/index/resource cases, size/ratio/budget limits, Node version, oversized sparse input, output symlink, worker boundary, ASF malformed input и Jimp ESM compatibility.

## Повторное экспериментальное подтверждение

| Источник (provenance) | Resources | Round-trip | Максимум RSS worker |
|---|---:|---|---:|
| `SimulationFullBuild0.package` (original game) | 59 820 | TGI и raw unknown payload сохранены; Combined XML стабилен; два output byte-identical | ~1.0–1.2 GiB |
| `SimulationDeltaBuild0.package` (original game) | 132 250 | TGI и raw unknown payload сохранены; input DATA v`0x0101` стал XML; normalized DOM и повторный output стабильны | ~1.85–1.91 GiB |

Максимальные RSS относятся к worker и не включают parent process с input snapshot. FullBuild input — 24 788 352 bytes, DeltaBuild — 70 628 857 bytes. Исходные игровые файлы использовались только для чтения; PACKAGE outputs создавались в `/tmp`.

## Остаточные ограничения и итог

- Пороговые значения — исследовательская политика, а не требования DBPF стандарта; большие legitimate mods могут быть отклонены.
- OS-level memory/process isolation, adversarial fuzz corpus, все codecs, Windows runtime, S4S и in-game output validation не выполнены. Windows compatibility не подтверждена.
- Перед production DBPF integration остаются OS-level RSS/process limits, license notice review, Node/Python boundary, расширенные codec/fuzz tests и game validation.
- `npm audit` remediated, но DATA `0x0101` → XML по-прежнему не считается lossless. Генератор Resource Keys и игровые ресурсы не создавались.

## Проверки

- `npm ci --prefix research/s4tk` — passed; patch applied.
- `npm test --prefix research/s4tk` — 20/20 passed.
- `npm audit --prefix research/s4tk` — 0 vulnerabilities.
- Hardened runner FullBuild и DeltaBuild — passed на macOS ARM64.
