def hhmmss_to_ms(s: str) -> float:
    """'HH:MM:SS[.mmm]' ET -> milliseconds since 04:00 ET (the app's time unit)."""
    h, m, rest = (s.split(":") + ["0", "0"])[:3]
    return ((int(h) * 3600 + int(m) * 60 + float(rest)) - 4 * 3600) * 1000.0
