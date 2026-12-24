"""云顶规划器阵容码：02 + 每位弈子 3 位十六进制 + TFTSet19。"""

from __future__ import annotations

SET_SUFFIX = "TFTSet19"
PREFIX = "02"


def encode_codes(tft_codes: list[str]) -> str:
    body = "".join(code.lower() for code in sorted(tft_codes))
    return f"{PREFIX}{body}{SET_SUFFIX}"


def decode_code(text: str) -> list[str]:
    raw = "".join(text.split())
    if not raw.startswith(PREFIX) or SET_SUFFIX not in raw:
        raise ValueError("阵容码需要以 02 开头，并以 TFTSet19 结尾")
    body = raw[len(PREFIX) : raw.rfind(SET_SUFFIX)]
    if not body or len(body) % 3 != 0:
        raise ValueError("阵容码里的弈子编号长度不正确")
    return [body[index : index + 3].lower() for index in range(0, len(body), 3)]
