import re

from app.core.constants import OZON_SOURCE, Marketplace
from app.dto.ozon_source import OzonSourceCell, OzonSourceHeader, OzonSourceSheet
from app.economics.sources import purchase_prices as source
from app.integrations.google_week_update import _google_service


def find_header(rows: tuple[tuple[OzonSourceCell, ...], ...]) -> OzonSourceHeader:
    required = {column for _, column in OZON_SOURCE.columns}
    for index, row in enumerate(rows[: OZON_SOURCE.header_search_rows]):
        columns = {source._header_key(value): offset for offset, value in enumerate(row)}
        if required.issubset(columns):
            return OzonSourceHeader(index=index, columns=columns)
    raise source.SourceDataError(
        "В листе OZON не найдены колонки: Артикул ОЗОН, Тег, Себес, руб, Проч.затр, руб, ДРР %"
    )


def identifier(value: OzonSourceCell) -> str | None:
    if isinstance(value, bool) or isinstance(value, int) and value > OZON_SOURCE.max_safe_float_id:
        return None
    if isinstance(value, float):
        if not value.is_integer() or value > OZON_SOURCE.max_safe_float_id:
            return None
        value = int(value)
    normalized = source._text(value).removeprefix("'")
    match = re.fullmatch(OZON_SOURCE.identifier_pattern, normalized)
    if not match or not match[1].replace(" ", "").strip("0"):
        return None
    return str(match[1]).replace(" ", "")


def read_sheets() -> tuple[OzonSourceSheet, ...]:
    service = _google_service(read_only=True)
    try:
        api = service.spreadsheets()
        metadata = api.get(
            spreadsheetId=source.SOURCE_SPREADSHEET_ID,
            fields="sheets.properties(sheetId,title,gridProperties.rowCount)",
        ).execute()
        tabs = [
            tab["properties"]
            for tab in metadata["sheets"]
            if tab["properties"]["title"].strip().upper().endswith(Marketplace.OZON)
        ]
        if not tabs:
            raise source.SourceDataError("В Google-таблице нет листов OZON")
        ranges = [
            source._quoted_sheet_range(tab["title"], tab["gridProperties"]["rowCount"], all_columns=True)
            for tab in tabs
        ]
        responses = [
            api.values()
            .batchGet(
                spreadsheetId=source.SOURCE_SPREADSHEET_ID,
                ranges=ranges,
                majorDimension="ROWS",
                valueRenderOption=render,
            )
            .execute()
            .get("valueRanges", [])
            for render in ("FORMATTED_VALUE", "UNFORMATTED_VALUE")
        ]
    except source.SourceDataError:
        raise
    except Exception as error:
        raise source.SourceDataError(f"Ошибка чтения листов OZON ({type(error).__name__})") from error
    finally:
        service.close()
    replies, raw = responses
    if len(replies) != len(tabs) or len(raw) != len(tabs):
        raise source.SourceDataError("Google Sheets API вернул не все запрошенные листы OZON")
    result = []
    for tab, reply, plain in zip(tabs, replies, raw, strict=True):
        title, separator, _ = str(reply.get("range") or "").rpartition("!")
        if title.startswith("'") and title.endswith("'"):
            title = title[1:-1].replace("''", "'")
        if not separator or title != tab["title"] or plain.get("range") != reply.get("range"):
            raise source.SourceDataError("Набор листов OZON не совпадает с запросом")
        rows = [list(row) for row in reply.get("values", [])]
        values = plain.get("values", [])
        if len(rows) != len(values):
            raise source.SourceDataError("Изменился состав листа OZON")
        header = find_header(tuple(tuple(r) for r in rows))
        column = header.columns[dict(OZON_SOURCE.columns)["product_id"]]
        for offset in range(header.index + 1, len(rows)):
            if (len(rows[offset]) > column) != (len(values[offset]) > column):
                raise source.SourceDataError("Изменился диапазон идентификаторов OZON")
            if len(rows[offset]) > column:
                actual = values[offset][column]
                shown = rows[offset][column]
                if identifier(actual) and identifier(shown) and identifier(actual) != identifier(shown):
                    raise source.SourceDataError("Изменились идентификаторы OZON")
                rows[offset][column] = actual
        result.append(
            OzonSourceSheet(sheet_id=tab["sheetId"], title=title, rows=tuple(tuple(r) for r in rows))
        )
    return tuple(result)
