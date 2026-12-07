#  _     _                            _s
# | |   (_)_ __ __  ___ __   __ _  __| |
# | |   | | '_ \\ \/ / '_ \ / _` |/ _` |
# | |___| | | | |>  <| |_) | (_| | (_| |
# |_____|_|_| |_/_/\_\ .__/ \__,_|\__,_|
#                    |_|
#
# Author: Andrianos Papamarkou
# Licence: GPL3
# https://github.com/apapamarkou/linxpad
# https://apapamarkou.github.io/linxpad/

from dataclasses import dataclass, field

_KNOWN_KEYS = frozenset(
    {
        "id",
        "name",
        "exec",
        "icon",
        "icon_name",
        "folderId",
        "sortId",
        "scan_counter",
        "comment",
        "desktop_id",
    }
)


@dataclass
class Application:
    id: str
    name: str
    exec: str
    icon: str | None = None
    icon_name: str | None = None
    folder_id: str | None = None
    sort_id: int = 0
    scan_counter: int = 0
    comment: str | None = None
    desktop_id: str | None = None
    extra: dict = field(default_factory=dict, repr=False, compare=False)

    def to_dict(self) -> dict:
        return {
            **self.extra,
            "id": self.id,
            "name": self.name,
            "exec": self.exec,
            "icon": self.icon,
            "icon_name": self.icon_name,
            "folderId": self.folder_id,
            "sortId": self.sort_id,
            "scan_counter": self.scan_counter,
            "comment": self.comment,
            "desktop_id": self.desktop_id,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Application":
        return cls(
            id=d["id"],
            name=d["name"],
            exec=d["exec"],
            icon=d.get("icon"),
            icon_name=d.get("icon_name"),
            folder_id=d.get("folderId"),
            sort_id=d.get("sortId", 0),
            scan_counter=d.get("scan_counter", 0),
            comment=d.get("comment"),
            desktop_id=d.get("desktop_id"),
            extra={k: v for k, v in d.items() if k not in _KNOWN_KEYS},
        )
