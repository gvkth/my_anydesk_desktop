from __future__ import annotations

import random
import string


def generate_desk_id() -> str:
    """AnyDesk-style 9-digit ID grouped as xxx xxx xxx."""
    digits = "".join(str(random.randint(0, 9)) for _ in range(9))
    return f"{digits[0:3]} {digits[3:6]} {digits[6:9]}"


def generate_password(length: int = 6) -> str:
    alphabet = string.ascii_uppercase + string.digits
    # Avoid ambiguous chars
    alphabet = alphabet.replace("O", "").replace("0", "").replace("I", "").replace("1", "")
    return "".join(random.choice(alphabet) for _ in range(length))


def normalize_desk_id(value: str) -> str:
    return "".join(ch for ch in value if ch.isdigit())
