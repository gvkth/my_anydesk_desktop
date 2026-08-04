from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

CONFIG_PATH = Path.home() / ".myanydesk" / "config.json"
DEFAULT_PORT = 7070


@dataclass
class HostConfig:
    desk_id: str
    password: str
    port: int = DEFAULT_PORT
    jpeg_quality: int = 55
    fps: int = 12
    scale: float = 0.55
    allow_input: bool = True

    def save(self) -> None:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    @classmethod
    def load_or_create(cls) -> HostConfig:
        if CONFIG_PATH.exists():
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            return cls(**{k: data[k] for k in cls.__dataclass_fields__ if k in data})

        from host.identity import generate_desk_id, generate_password

        cfg = cls(desk_id=generate_desk_id(), password=generate_password())
        cfg.save()
        return cfg
