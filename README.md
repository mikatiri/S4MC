# S4MC

Минимальное настольное приложение для создания и сохранения переносимых
проектов S4MC. На этом этапе проект содержит метаданные и пустой список
элементов; Trait/Buff editors и PACKAGE export не реализованы.

## Запуск на macOS

Требуется Python 3.12. Pip использует готовые wheels; Xcode Command Line Tools
могут понадобиться, если для вашей среды потребуется сборка зависимости из
исходников.

```sh
python3.12 --version
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m app.main
```

Для открытия проекта из терминала передайте путь к `project.json`:

```sh
python -m app.main "/path/to/MyMod/project.json"
```

Создавайте новый проект через **File → New Project** и указывайте путь
`project.json` внутри новой или существующей папки проекта. Проект переносим:
его JSON-файл содержит все текущие данные, а резервные копии находятся в
`.s4mc/backups/` рядом с ним.

## Проверки

```sh
pytest
ruff check .
```

На текущем этапе полный Ruff также сообщает о существующем import-order
замечании в `sims4/strings/stbl.py`; STBL-модуль в рамках этой работы не
изменялся. Все новые модули приложения и их тесты Ruff проходят.

SQLite, S4TK, игровые форматы, редакторы и экспорт в PACKAGE в приложение не
подключены.
