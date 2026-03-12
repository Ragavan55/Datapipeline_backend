try:
    from langdetect import detect
except Exception:
    def detect(text: str) -> str:
        # Fallback naive detector
        if not text:
            return "unknown"
        code = "en"
        if any(ord(c) > 0x0400 for c in text):
            code = "multi"
        return code


def detect_language(text: str) -> str:
    try:
        return detect(text)
    except Exception:
        return "unknown"
