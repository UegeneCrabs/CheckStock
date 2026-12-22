from typing import Self

from app.dto.stores import Store

STORES: dict[str, Store] = {
    "rimili": Store(name="RIMILI", color="#E63946", initials="RI", text="#fff"),
    "tris": Store(name="TRIS", color="#2A9D8F", initials="TR", text="#fff"),
    "rockkiddo": Store(name="ROCKKIDDO", color="#E9C46A", initials="RK", text="#1f2a44"),
    "trusthome": Store(name="TRUSTHOME", color="#8338EC", initials="TH", text="#fff"),
    "sokoloff": Store(name="SOKOLOFF", color="#3A86FF", initials="SO", text="#fff"),
    "gogol": Store(name="GOGOL", color="#06D6A0", initials="GO", text="#fff"),
    "toyka": Store(name="TOYKA", color="#FF6D00", initials="TO", text="#fff"),
}


class StoreSlug(str):
    def __new__(cls, value: str) -> Self:
        if not isinstance(value, str) or value not in STORES:
            raise ValueError(f"Неизвестный кабинет: {value!r}")
        return super().__new__(cls, value)


# Project labels used in Google Sheets (also used by the arrivals register).
PROJECT_STORE_ALIASES = {
    **{slug.casefold(): slug for slug in STORES},
    **{store.name.casefold(): slug for slug, store in STORES.items()},
    "хочушар": "rimili",
    "bth": "trusthome",
    "гоголь": "gogol",
    "ракета": "gogol",
}
