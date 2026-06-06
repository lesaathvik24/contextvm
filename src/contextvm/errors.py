class BudgetExceededError(Exception):
    def __init__(self, pinned_tokens: int, budget: int) -> None:
        self.pinned_tokens = pinned_tokens
        self.budget = budget
        super().__init__(
            f"pinned messages require {pinned_tokens} tokens but the budget is {budget}; "
            f"unpin something or raise the budget"
        )
