import re

SIZE_UNITS = {"B": 1, "KB": 1024, "MB": 1024**2, "GB": 1024**3}
TIME_UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}


def parse_size(size_str: str) -> int:
    """Parse a human-readable size string (e.g. '1KB', '2.5GB') to bytes."""
    size_str = size_str.strip()
    match = re.fullmatch(r"(\d+(\.\d+)?)\s*([KMG]?B?)?$", size_str, re.IGNORECASE)
    if not match:
        raise ValueError(f"Invalid size format: '{size_str}'")

    value_str, _, unit = match.groups()
    unit = (unit or "B").upper()
    if unit in {"K", "M", "G"}:
        unit += "B"
    return int(float(value_str) * SIZE_UNITS[unit])


def parse_time(time_str: str) -> int:
    """Parse a human-readable time string (e.g. '5m', '2h') to seconds."""
    time_str = time_str.strip()
    match = re.fullmatch(r"(\d+(\.\d+)?)\s*([smhdw])?$", time_str, re.IGNORECASE)
    if not match:
        raise ValueError(f"Invalid time format: '{time_str}'")

    value_str, _, unit = match.groups()
    unit = unit.lower() if unit else "s"
    return int(float(value_str) * TIME_UNITS[unit])
