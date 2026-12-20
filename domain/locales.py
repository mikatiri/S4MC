"""Locale codes confirmed by the installed-game STBL examples."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class GameLocale:
    code: str
    display_name: str


VERIFIED_GAME_LOCALES = (
    GameLocale(code="en_US", display_name="English (United States)"),
    GameLocale(code="ru_RU", display_name="Russian (Russia)"),
)
