"""Start the S4MC desktop application."""

import argparse
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from application.project_service import ProjectService
from presentation.main_window import MainWindow
from storage.project_repository import ProjectRepository, ProjectRepositoryError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="S4MC project workspace")
    parser.add_argument(
        "project",
        nargs="?",
        type=Path,
        help="open an existing project.json file",
    )
    arguments = parser.parse_args(argv)

    application = QApplication.instance() or QApplication([sys.argv[0]])
    project_service = ProjectService(ProjectRepository())
    try:
        project = (
            project_service.open_project(arguments.project)
            if arguments.project is not None
            else None
        )
    except ProjectRepositoryError as error:
        print(f"Could not open project: {error}", file=sys.stderr)
        return 2

    window = MainWindow(project_service, project, arguments.project)
    window.show()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
