"""Which farmer the Lesson 2 page is speaking as.

The saved field belongs to the farmer, not the chat. `farmer-001` keeps that memory.
A new id starts with none. Switching back does not restart the backend.
"""


def next_farmer_id(choices: list[str]) -> str:
    """The next `farmer-00N` id after the ones already on the page."""
    numbers = []
    for choice in choices:
        tail = choice.removeprefix("farmer-")
        if tail.isdigit():
            numbers.append(int(tail))
    return f"farmer-{(max(numbers) if numbers else 0) + 1:03d}"
