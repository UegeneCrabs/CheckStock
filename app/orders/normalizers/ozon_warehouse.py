import json

from app.core.constants import OrderScheme


def posting_warehouse(raw: str | None, scheme: str) -> str | None:
    if not raw:
        return None
    try:
        posting = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(posting, dict):
        return None
    if scheme == OrderScheme.FBO:
        data, field = posting.get("analytics_data"), "warehouse_name"
    elif scheme == OrderScheme.FBS:
        data, field = posting.get("delivery_method"), "warehouse"
    else:
        return None
    name = data.get(field) if isinstance(data, dict) else None
    return (name.strip() or None) if isinstance(name, str) else None
