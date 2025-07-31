def guard_prompt_length(text: str, max_chars: int = 30000) -> str:
    if len(text) <= max_chars:
        return text
    truncated = text[-25000:]
    return "NOTE: Prompt truncated due to size. Showing most recent content:\n" + truncated
