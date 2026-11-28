class TokenManager:
    """
    Tracks and estimates token usage across LLM extractions.
    """

    def __init__(self):
        self.total_prompt_tokens = 0
        self.total_completion_tokens = 0

    def estimate_tokens(self, text: str) -> int:
        if not text:
            return 0
        # Heuristic estimation: ~4 chars per token
        return max(len(text.split()), len(text) // 4)

    def record_usage(self, prompt_tokens: int, completion_tokens: int):
        self.total_prompt_tokens += prompt_tokens
        self.total_completion_tokens += completion_tokens

    @property
    def total_tokens(self) -> int:
        return self.total_prompt_tokens + self.total_completion_tokens


token_manager = TokenManager()
