"""영어 사전. 화면(모듈)마다 파일을 나눠 두고 여기서 하나로 합친다: {한국어 원문: 영어}."""
from __future__ import annotations

import importlib
import pkgutil

EN: dict[str, str] = {}
for _info in pkgutil.iter_modules(__path__):
    if _info.name.startswith("en_"):
        EN.update(importlib.import_module(f"{__name__}.{_info.name}").EN)
