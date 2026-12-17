"""Indian GSTIN generation and checksum validation utilities."""

import random
import re

GSTIN_CHARSET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GSTIN_PATTERN = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")

STATE_NAMES = {
    "07": "Delhi",
    "24": "Gujarat",
    "27": "Maharashtra",
    "29": "Karnataka",
    "33": "Tamil Nadu",
}


def compute_gstin_checksum(gstin_prefix_14: str) -> str:
    """Compute the 15th checksum character for a 14-character GSTIN prefix."""
    if len(gstin_prefix_14) != 14:
        raise ValueError("GSTIN prefix must be exactly 14 characters.")

    total = 0
    for idx, ch in enumerate(gstin_prefix_14):
        code_point = GSTIN_CHARSET.index(ch)
        factor = 1 if idx % 2 == 0 else 2
        product = code_point * factor
        quotient, remainder = divmod(product, 36)
        total += quotient + remainder

    check_code = (36 - (total % 36)) % 36
    return GSTIN_CHARSET[check_code]


def is_valid_gstin(gstin: str) -> bool:
    """Validate GSTIN format and its 15th character mod-36 checksum."""
    if not GSTIN_PATTERN.match(gstin):
        return False
    expected = compute_gstin_checksum(gstin[:14])
    return gstin[14] == expected


def generate_gstin(state_code: str, rng: random.Random) -> str:
    """Generate a valid-format 15-character GSTIN with a valid checksum."""
    if state_code not in STATE_NAMES:
        raise ValueError(f"Unsupported state code: {state_code}")

    pan_letters_1 = "".join(rng.choices("ABCDEFGHIJKLMNOPQRSTUVWXYZ", k=5))
    pan_digits = "".join(rng.choices("0123456789", k=4))
    pan_letter_2 = rng.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    entity_num = rng.choice("123456789")
    prefix_14 = f"{state_code}{pan_letters_1}{pan_digits}{pan_letter_2}{entity_num}Z"
    checksum = compute_gstin_checksum(prefix_14)
    return f"{prefix_14}{checksum}"


def corrupt_gstin(valid_gstin: str, rng: random.Random) -> str:
    """Return an invalid GSTIN by altering the checksum character."""
    original_check = valid_gstin[14]
    candidates = [c for c in GSTIN_CHARSET if c != original_check]
    bad_check = rng.choice(candidates)
    return f"{valid_gstin[:14]}{bad_check}"
