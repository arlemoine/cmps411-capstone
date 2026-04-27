from fastapi import Header

async def get_current_user_id(x_user_id: str | None = Header(None)) -> str:
    return x_user_id or "system"
