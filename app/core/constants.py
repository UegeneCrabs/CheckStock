from dataclasses import dataclass, replace
from datetime import date, timedelta, timezone
from decimal import Decimal
from enum import IntEnum, StrEnum
from http import HTTPMethod as HTTPMethod
from http import HTTPStatus as HTTPStatus
from typing import Final, Literal, NamedTuple


@dataclass(frozen=True, slots=True, kw_only=True)
class ProfilingLimits:
    max_sql_shapes: int = 256
    max_sql_signatures: int = 4096
    slow_seconds: float = 0.1
    monitor_slots: tuple[int, ...] = (3, 4)


PROFILING: Final = ProfilingLimits()


class StockTransitKind(StrEnum):
    FF_TRANSFER = "ff_transfer"
    FBO_SHIPMENT = "fbo_shipment"


class StockErrorCode(StrEnum):
    INBOUND_ONLY_FULFILLMENT = "stock_fulfillment_inbound_only"


@dataclass(frozen=True, slots=True, kw_only=True)
class FulfillmentPolicyConfig:
    inbound_only: tuple[str, ...] = ("ДЕТСКИЙ МИР", "АВИТО")


FULFILLMENT_POLICY: Final = FulfillmentPolicyConfig()


class FboStockState(StrEnum):
    PENDING = "pending"
    ACTIVE = "active"
    ACCEPTED = "accepted"
    HISTORICAL = "historical"
    CANCELLED = "cancelled"


class FboStockIssue(StrEnum):
    NONE = ""
    SHORTAGE = "shortage"
    LEGACY = "legacy_review"
    UNCONFIRMED = "unconfirmed"
    CANCELLED = "cancelled_review"


class FboStockAction(StrEnum):
    SELECT_FULFILLMENT = "select_fulfillment"
    POST = "post"
    LINK = "link"
    RETURN = "return"


class FboStockErrorCode(StrEnum):
    INBOUND_ONLY_FULFILLMENT = StockErrorCode.INBOUND_ONLY_FULFILLMENT
    INVALID_FULFILLMENT = "fbo_invalid_fulfillment"
    FULFILLMENT_REQUIRED = "fbo_fulfillment_required"
    WMS_REQUEST_NUMBER_REQUIRED = "fbo_wms_request_number_required"
    FULFILLMENT_LOCKED = "fbo_fulfillment_locked"
    FULFILLMENT_STATUS = "fbo_fulfillment_status"
    INVALID_REQUEST = "fbo_invalid_request"
    CONFLICT = "fbo_request_conflict"
    MISSING = "fbo_supply_missing"
    UNCONFIRMED = "fbo_supply_unconfirmed"
    INVALID_LINK = "fbo_invalid_link"
    INVALID_RETURN = "fbo_invalid_return"
    MANUAL_DISABLED = "fbo_manual_disabled"


@dataclass(frozen=True, slots=True, kw_only=True)
class FboStockConfig:
    wb_active: frozenset[str] = frozenset({"2", "3", "4", "6"})
    ozon_data_filling: str = "DATA_FILLING"
    ozon_reports_confirmation: str = "REPORTS_CONFIRMATION_AWAITING"
    ozon_active: frozenset[str] = frozenset(
        {
            ozon_data_filling,
            "READY_TO_SUPPLY",
            "ACCEPTED_AT_SUPPLY_WAREHOUSE",
            "IN_TRANSIT",
            "ACCEPTANCE_AT_STORAGE_WAREHOUSE",
            ozon_reports_confirmation,
            "REPORT_REJECTED",
            "OVERDUE",
        }
    )
    yandex_active: frozenset[str] = frozenset(
        {
            "CREATED",
            "VALIDATED",
            "PUBLISHED",
            "ACCEPTED_BY_WAREHOUSE_SYSTEM",
            "NEED_PREPARATION",
            "REGISTERED_IN_ELECTRONIC_QUEUE",
            "ARRIVED_TO_SERVICE",
            "ARRIVED_TO_XDOC_SERVICE",
            "SHIPPED_TO_SERVICE",
            "WAREHOUSE_HANDLING",
            "WAREHOUSE_SIGNED_ACT",
        }
    )
    wb_accepted: str = "5"
    wb_deleted: str = "deleted"
    ozon_accepted: str = "COMPLETED"
    yandex_accepted: str = "FINISHED"
    ozon_returned: frozenset[str] = frozenset({"CANCELLED", "REJECTED_AT_SUPPLY_WAREHOUSE"})
    yandex_returned: frozenset[str] = frozenset({"CANCELLED"})
    history_days: int = 90
    batch_kind: str = StockTransitKind.FBO_SHIPMENT.value
    batch_active: str = "in_transit"
    batch_partial: str = "partial"
    batch_accepted: str = "received"
    batch_cancelled: str = "cancelled"
    dispatch_operation: str = "fbo_dispatch"
    receive_operation: str = "fbo_receive"
    reopen_operation: str = "fbo_receive_revert"
    return_operation: str = "fbo_cancel"
    source: str = "marketplace_api"
    stage_unknown: str = "unknown"
    stage_cancelled: str = "cancelled"
    snapshot_confirmed: frozenset[str] = frozenset({"ok", "partial"})
    request_pattern: str = r"[A-Za-z0-9_-]{16,128}"


FBO_STOCK: Final = FboStockConfig()


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonInboundConfig:
    list_path: str = "/v3/supply-order/list"
    details_path: str = "/v3/supply-order/get"
    bundle_path: str = "/v1/supply-order/bundle"
    acts_path: str = "/v1/supply-order/act/product/get"
    clusters_path: str = "/v1/cluster/list"
    cluster_type: str = "CLUSTER_TYPE_OZON"
    page_size: int = 100
    details_batch_size: int = 50
    snapshot_read_batch: int = 2
    acceptance_act: str = "ACCEPTANCE"
    act_minimum_spacing_seconds: float = 2
    act_exhausted_wait_seconds: float = 60
    act_retry_timeout_seconds: float = 75
    act_pass_timeout_seconds: float = 300
    act_states: frozenset[str] = frozenset(
        {
            "ACCEPTANCE_AT_STORAGE_WAREHOUSE",
            FBO_STOCK.ozon_reports_confirmation,
            "REPORT_REJECTED",
            "COMPLETED",
        }
    )


OZON_INBOUND: Final = OzonInboundConfig()


class LocalService(StrEnum):
    WEB = "web"
    SCHEDULER = "scheduler"


@dataclass(frozen=True, slots=True, kw_only=True)
class DevelopmentConfig:
    host: str = "127.0.0.1"
    port: int = 8000
    web_app: str = "app.main:app"
    worker_module: str = "app.jobs.worker"
    poll_seconds: float = 0.1
    watch_timeout_ms: int = 100
    reload_debounce_ms: int = 300
    shutdown_seconds: float = 60
    force_wait_seconds: float = 5
    start_token: bytes = b"1"


DEVELOPMENT: Final = DevelopmentConfig()


@dataclass(frozen=True, slots=True, kw_only=True)
class WindowsProcessConfig:
    extended_limit_information: int = 9
    kill_on_job_close: int = 0x2000
    process_set_quota_and_terminate: int = 0x0101


WINDOWS_PROCESS: Final = WindowsProcessConfig()


@dataclass(frozen=True, slots=True, kw_only=True)
class WbAnalyzerConstants:
    first_week: date = date(2000, 1, 3)
    first_hour: int = 8
    hourly_d: tuple[float, ...] = (
        0.18,
        0.23,
        0.30,
        0.36,
        0.42,
        0.48,
        0.54,
        0.60,
        0.66,
        0.71,
        0.76,
        0.81,
        0.87,
        0.92,
        0.96,
        1.00,
    )
    fallback_d: float = 1.0
    max_d: float = 1_000_000


WB_ANALYZER: Final = WbAnalyzerConstants()


@dataclass(frozen=True, slots=True, kw_only=True)
class WbOrderFeedConstants:
    path: str = "/api/analytics/v1/order-feed"
    page_size: int = 10_000
    cancelled_status: str = "cancel"
    statuses: frozenset[str] = frozenset({"created", "buyout", "cancel", "return", "returnDefective"})


WB_ORDER_FEED: Final = WbOrderFeedConstants()


class SupplyStockAction(StrEnum):
    MARK = "supply_arrival_stock_mark"
    UNMARK = "supply_arrival_stock_unmark"


class Marketplace(StrEnum):
    WB = "WB"
    OZON = "OZON"
    YANDEX_MARKET = "YANDEX MARKET"


class OrderScheme(StrEnum):
    FBO = "fbo"
    FBS = "fbs"


class OzonStockScheme(StrEnum):
    FBO = "fbo"
    FBS = "fbs"
    RFBS = "rfbs"


class OzonProductWorkState(StrEnum):
    ACTIVE = "active"
    NO_STOCK = "no_stock"
    NOT_FOUND = "not_found"


class OzonStockView(StrEnum):
    WORKING = "working"
    IN_STOCK = "in_stock"
    ALL = "all"
    OUT_OF_STOCK = "out_of_stock"


OZON_STOCK_SOURCE: Final = "stocks"


class OrderSyncStage(StrEnum):
    CREDENTIALS = "credentials"
    LOAD = "load"
    SAVE = "save"


class JobStatus(StrEnum):
    PARTIAL = "partial"
    RUNNING = "running"
    SUCCESS = "success"
    ERROR = "error"


class JobTrigger(StrEnum):
    SCHEDULED = "scheduled"
    MANUAL = "manual"


class JobScope(StrEnum):
    GLOBAL = "global"
    STORES = "stores"
    STORE_MARKETPLACES = "store_marketplaces"


class YandexSyncSource(StrEnum):
    ORDERS = "orders"
    REPUTATION = "reputation"
    ADVERTISING = "advertising"
    BUYOUT = "buyout"


class DatabaseDialect(StrEnum):
    SQLITE = "sqlite"
    POSTGRESQL = "postgresql"


@dataclass(frozen=True, slots=True, kw_only=True)
class RetiredReportStorageConfig:
    advisory_lock: str = "retired_report_tables"
    drop_order: tuple[str, ...] = (
        "finance_yandex_operations",
        "finance_yandex_heads",
        "finance_yandex_attempts",
        "finance_yandex_snapshots",
        "finance_yandex_connections",
        "finance_yandex_report_tickets",
        "finance_yandex_unallocated",
        "finance_yandex_costs",
        "stock_operation_report_flags",
        "economics_daily_events",
    )


RETIRED_REPORT_STORAGE: Final = RetiredReportStorageConfig()


class SortDirection(StrEnum):
    ASC = "ASC"
    DESC = "DESC"


class OzonErrorCode(IntEnum):
    UNKNOWN = 2
    DEADLINE_EXCEEDED = 4
    RESOURCE_EXHAUSTED = 8
    INTERNAL = 13
    UNAVAILABLE = 14


@dataclass(frozen=True, slots=True, kw_only=True)
class SyncJobMetadata:
    name: str
    title: str
    description: str
    schedule: str | None
    scope: JobScope
    marketplaces: tuple[Marketplace, ...]
    manual_run: bool = True


@dataclass(frozen=True, slots=True, kw_only=True)
class TimeConstants:
    seconds_per_minute: int = 60
    seconds_per_hour: int = 3_600
    seconds_per_day: int = 86_400
    milliseconds_per_second: int = 1000
    moscow_timezone: timezone = timezone(timedelta(hours=3), name="MSK")


TIME: Final = TimeConstants()


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonOrdersConfig:
    lookback_days: int = 21
    window_days: int = 30
    run_hour_msk: int = 3
    retry_delays_seconds: tuple[int, ...] = (60, 300, 900)
    schemes: tuple[OrderScheme, ...] = (OrderScheme.FBO, OrderScheme.FBS)
    max_error_length: int = 1500
    health_scope: str = "orders"
    coverage_source: str = "orders"
    money_quantum: str = "0.01"
    interval_seconds: int = 1800
    retry_days: int = 7
    lock_prefix: str = "ozon-orders:"
    pending_batch_size: int = 100
    pending_index: str = "idx_sales_order_lines_pending"


OZON_ORDERS: Final = OzonOrdersConfig()


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonSourceConfig:
    cost_fields: tuple[str, ...] = ("purchase_price", "fulfillment_cost", "team_commission_percent")
    identifier_pattern: str = r"([0-9]+|[0-9]{1,3}(?: [0-9]{3})+)(?:[.,]0+)?"
    max_safe_float_id: int = 2**53 - 1
    columns: tuple[tuple[str, str], ...] = (
        ("product_id", "артикулозон"),
        ("tag", "тег"),
        ("purchase_price", "себесруб"),
        ("fulfillment_cost", "прочзатрруб"),
        ("team_commission", "дрр"),
    )
    header_search_rows: int = 20
    unmatched_example_limit: int = 10
    not_ozon_key: str = "нетнаозон"
    empty_tags: frozenset[str] = frozenset({"#N/A", "N/A", "-"})
    week_pattern: str = r"^W\d+"


OZON_SOURCE: Final = OzonSourceConfig()


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonNewnessConfig:
    max_days: int = 21
    stock_schemes: tuple[str, ...] = ("fbo", "fbs")


OZON_NEWNESS: Final = OzonNewnessConfig()


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonApiConfig:
    base_url: str = "https://api-seller.ozon.ru"
    fbo_postings_path: str = "/v2/posting/fbo/list"
    fbo_postings_v3_path: str = "/v3/posting/fbo/list"
    fbo_postings_v3_page_size: int = 100
    fbs_postings_v3_path: str = "/v3/posting/fbs/list"
    fbs_postings_v4_path: str = "/v4/posting/fbs/list"
    product_info_path: str = "/v3/product/info/list"
    product_info_batch_size: int = 1000
    page_size: int = 1000
    fbs_postings_v4_page_size: int = 50
    max_postings: int = 500_000
    validation_error_details_limit: int = 5
    legacy_response_error_length: int = 300
    error_body_length: int = 200
    tokens_cache_size: int = 8
    subscription_error_marker: str = "not available with existing subscription"
    subscription_error_message: str = "метод недоступен на текущей подписке Ozon (403)"


OZON_API: Final = OzonApiConfig()


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonPromotionsConfig:
    actions_path: str = "/v1/actions"
    candidates_path: str = "/v2/actions/candidates"
    products_path: str = "/v2/actions/products"
    page_size: int = 100
    max_pages: int = 500
    cache_size: int = 128
    currency: str = "RUB"
    price_decimal_places: int = 2
    settings_scope: str = "__ozon_promotions__"
    update_path: str = "/v1/actions/products/update"
    entry_lock_prefix: str = "ozon-promotion-entry:"
    entry_history_limit: int = 10
    entry_reason_max_length: int = 1000
    entry_write_attempts: int = 1


OZON_PROMOTIONS: Final = OzonPromotionsConfig()


class OzonPromotionStatus(StrEnum):
    PARTICIPATING = "participating"
    CANDIDATE = "candidate"
    UNKNOWN = "unknown"


class OzonPromotionIssue(StrEnum):
    ACCESS_DENIED = "access_denied"
    UNAVAILABLE = "unavailable"
    INCOMPLETE = "incomplete"
    TIMEOUT = "timeout"


class OzonEntryState(StrEnum):
    PREPARED = "prepared"
    BLOCKED = "blocked"
    CHECKING = "checking"
    SENDING = "sending"
    VERIFYING = "verifying"
    UNCERTAIN = "uncertain"
    SUCCEEDED = "succeeded"
    REJECTED = "rejected"
    CHANGED = "changed"
    EXPIRED = "expired"
    ALREADY = "already_participating"
    FAILED = "failed"


class OzonEntryIssue(StrEnum):
    ACTION_UNAVAILABLE = "action_unavailable"
    NOT_CANDIDATE = "not_candidate"
    INCOMPLETE = "incomplete"
    STOCK_UNKNOWN = "stock_unknown"
    NO_STOCK = "no_stock"
    QUARANTINED = "quarantined"
    FROZEN = "frozen"
    ENDED = "ended"
    PRICE_UNAVAILABLE = "price_unavailable"
    CURRENCY = "currency"
    PRICE_LIMIT = "price_limit"
    STOCK_REQUIRED = "stock_required"
    STOCK_LIMIT = "stock_limit"
    STOCK_UNSUPPORTED = "stock_unsupported"
    ACCESS_DENIED = "access_denied"
    UNAVAILABLE = "unavailable"
    BUSY = "busy"
    EXPIRED = "expired"
    CHANGED = "changed"
    REJECTED = "rejected"
    WRITE_UNCERTAIN = "write_uncertain"
    VERIFY_FAILED = "verify_failed"
    INTERRUPTED = "interrupted"


OZON_ENTRY_PENDING: Final = (
    OzonEntryState.CHECKING,
    OzonEntryState.SENDING,
    OzonEntryState.VERIFYING,
    OzonEntryState.UNCERTAIN,
)


class OzonLogisticsState(StrEnum):
    AVAILABLE = "available"
    MISSING = "missing"
    INSUFFICIENT = "insufficient"
    PARTIAL = "partial"


class OzonLogisticsPart(StrEnum):
    FORWARD = "forward"
    REVERSE = "reverse"
    HANDLING = "handling"
    LAST_MILE = "last_mile"
    EXTRA = "extra"


class OzonVolumeState(StrEnum):
    AVAILABLE = "available"
    VOLUME_MISSING = "volume_missing"
    PRICE_MISSING = "price_missing"
    ROUTE_MISSING = "route_missing"
    ROUTE_UNAVAILABLE = "route_unavailable"
    TARIFF_UNAVAILABLE = "tariff_unavailable"


OZON_FBO_COST_WINDOW_DAYS: Final = 30


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonLogisticsConfig:
    cancellation_return_type: str = "Cancellation"
    pre_handoff_reasons: tuple[str, ...] = ("509",)
    handoff_refusal_reasons: tuple[str, ...] = ("79", "587")
    window_days: int = OZON_FBO_COST_WINDOW_DAYS
    formula_version: int = 4
    run_hour_msk: int = 5
    accrual_path: str = "/v1/finance/accrual/postings"
    types_path: str = "/v1/finance/accrual/types"
    returns_path: str = "/v1/returns/list"
    attributes_path: str = "/v4/product/info/attributes"
    accrual_batch_size: int = 200
    returns_page_size: int = 500
    attributes_batch_size: int = 100
    max_returns: int = 500_000
    lock_prefix: str = "ozon-logistics:"
    delivered_status: str = "delivered"
    cancelled_status: str = "cancelled"
    client_return_type: str = "ClientReturn"
    currency: str = "RUB"
    tariff_price_limit: int = 300
    tariffs_relative_path: str = "ozon/data/logistics-tariffs.json"
    volume_max_digits: int = 20
    volume_decimal_places: int = 9
    max_volume_l: int = 1_000_000_000
    cluster_max_length: int = 100
    return_packaging_services: frozenset[str] = frozenset(("PackageCost", "PackingFee"))
    early_services: frozenset[str] = frozenset(
        (
            "ItemPacking",
            "ItemSealing",
            "CourierPickUpByOzon",
            "CourierPickUpReinvoice",
        )
    )
    accrual_parts: tuple[tuple[str, OzonLogisticsPart], ...] = (
        ("Logistic", OzonLogisticsPart.FORWARD),
        ("ReturnFlowLogistic", OzonLogisticsPart.REVERSE),
        ("PickUpPointReturnAcceptance", OzonLogisticsPart.HANDLING),
        ("LastMileCourier", OzonLogisticsPart.LAST_MILE),
        ("DeliveryToHandoverPlaceByOzon", OzonLogisticsPart.LAST_MILE),
        ("PackageCost", OzonLogisticsPart.EXTRA),
        ("PackingFee", OzonLogisticsPart.EXTRA),
        ("ItemPacking", OzonLogisticsPart.EXTRA),
        ("ItemSealing", OzonLogisticsPart.EXTRA),
        ("CourierPickUpByOzon", OzonLogisticsPart.EXTRA),
        ("CourierPickUpReinvoice", OzonLogisticsPart.EXTRA),
        ("Cancellation", OzonLogisticsPart.EXTRA),
        ("ClientReturn", OzonLogisticsPart.EXTRA),
        ("PartialReturn", OzonLogisticsPart.EXTRA),
    )


OZON_LOGISTICS: Final = OzonLogisticsConfig()


class OzonAverageLogisticsBand(NamedTuple):
    upper_l: Decimal
    local_up_to_300: Decimal
    nonlocal_up_to_300: Decimal
    local_over_300: Decimal
    nonlocal_over_300: Decimal


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonNewProductLogisticsConfig:
    return_handling: Decimal = Decimal(15)
    last_mile_estimate: Decimal = Decimal(25)
    bands: tuple[OzonAverageLogisticsBand, ...] = (
        OzonAverageLogisticsBand(
            Decimal("0.2"), Decimal("17.08"), Decimal("20.15760112"), Decimal("68.16"), Decimal("78.73221757")
        ),
        OzonAverageLogisticsBand(
            Decimal("0.4"), Decimal("18.56"), Decimal("22.26220363"), Decimal("74.96"), Decimal("88.0404463")
        ),
        OzonAverageLogisticsBand(
            Decimal("0.6"), Decimal("19.4"), Decimal("23.79358438"), Decimal("78.28"), Decimal("94.67364017")
        ),
        OzonAverageLogisticsBand(
            Decimal("0.8"), Decimal("19.84"), Decimal("25.53974895"), Decimal("78.28"), Decimal("94.78940028")
        ),
        OzonAverageLogisticsBand(
            Decimal("1"), Decimal("20.52"), Decimal("27.81868898"), Decimal("78.28"), Decimal("97.9944212")
        ),
        OzonAverageLogisticsBand(
            Decimal("1.25"),
            Decimal("22.52"),
            Decimal("30.78382148"),
            Decimal("80.88"),
            Decimal("106.3430962"),
        ),
        OzonAverageLogisticsBand(
            Decimal("1.5"), Decimal("23.48"), Decimal("33.84518828"), Decimal("84.48"), Decimal("116.0460251")
        ),
        OzonAverageLogisticsBand(
            Decimal("1.75"), Decimal("24.2"), Decimal("36.44351464"), Decimal("84.48"), Decimal("116.0864714")
        ),
        OzonAverageLogisticsBand(
            Decimal("2"), Decimal("24.8"), Decimal("39.19246862"), Decimal("84.48"), Decimal("116.0864714")
        ),
        OzonAverageLogisticsBand(
            Decimal("3"), Decimal("27.8"), Decimal("46.53277545"), Decimal("84.48"), Decimal("120.9121339")
        ),
        OzonAverageLogisticsBand(
            Decimal("4"), Decimal("30.32"), Decimal("57.05160391"), Decimal("87.92"), Decimal("145.7126918")
        ),
        OzonAverageLogisticsBand(
            Decimal("5"), Decimal("33.44"), Decimal("68.68898187"), Decimal("98.68"), Decimal("175.6541144")
        ),
        OzonAverageLogisticsBand(
            Decimal("6"), Decimal("36.64"), Decimal("80.72803347"), Decimal("98.68"), Decimal("177.0543933")
        ),
        OzonAverageLogisticsBand(
            Decimal("7"), Decimal("53.6"), Decimal("107.2803347"), Decimal("110.04"), Decimal("192.6527197")
        ),
        OzonAverageLogisticsBand(
            Decimal("8"), Decimal("58.68"), Decimal("121.1938633"), Decimal("110.12"), Decimal("198.6122734")
        ),
        OzonAverageLogisticsBand(
            Decimal("9"), Decimal("64.48"), Decimal("136.9149233"), Decimal("110.92"), Decimal("206.3026499")
        ),
        OzonAverageLogisticsBand(
            Decimal("10"), Decimal("66.08"), Decimal("147.0767085"), Decimal("110.92"), Decimal("208.6624826")
        ),
        OzonAverageLogisticsBand(
            Decimal("11"), Decimal("75.56"), Decimal("163.7154812"), Decimal("113"), Decimal("215.5606695")
        ),
        OzonAverageLogisticsBand(
            Decimal("12"), Decimal("77.96"), Decimal("176.4658298"), Decimal("113"), Decimal("215.7405858")
        ),
        OzonAverageLogisticsBand(
            Decimal("13"), Decimal("84.32"), Decimal("192.6499303"), Decimal("113"), Decimal("222.5299861")
        ),
        OzonAverageLogisticsBand(
            Decimal("14"), Decimal("88.48"), Decimal("204.0111576"), Decimal("117.36"), Decimal("235.2301255")
        ),
        OzonAverageLogisticsBand(
            Decimal("15"), Decimal("94.2"), Decimal("220.8619247"), Decimal("124.16"), Decimal("254.4504881")
        ),
        OzonAverageLogisticsBand(
            Decimal("17"),
            Decimal("103.32"),
            Decimal("238.7419805"),
            Decimal("132.76"),
            Decimal("276.4588563"),
        ),
        OzonAverageLogisticsBand(
            Decimal("20"), Decimal("110.44"), Decimal("268.5355649"), Decimal("145"), Decimal("308.9846583")
        ),
        OzonAverageLogisticsBand(
            Decimal("25"), Decimal("117"), Decimal("311.8019526"), Decimal("159.52"), Decimal("359.9623431")
        ),
        OzonAverageLogisticsBand(
            Decimal("30"), Decimal("133.4"), Decimal("364.6875872"), Decimal("181.08"), Decimal("416.3174157")
        ),
        OzonAverageLogisticsBand(
            Decimal("35"),
            Decimal("144.64"),
            Decimal("412.6389281"),
            Decimal("198.76"),
            Decimal("465.6298422"),
        ),
        OzonAverageLogisticsBand(
            Decimal("40"),
            Decimal("159.84"),
            Decimal("454.2313218"),
            Decimal("220.68"),
            Decimal("516.8583942"),
        ),
        OzonAverageLogisticsBand(
            Decimal("45"), Decimal("166.92"), Decimal("495.1656891"), Decimal("236.2"), Decimal("563.3928036")
        ),
        OzonAverageLogisticsBand(
            Decimal("50"),
            Decimal("180.56"),
            Decimal("540.3898051"),
            Decimal("260.32"),
            Decimal("606.6259781"),
        ),
        OzonAverageLogisticsBand(
            Decimal("60"),
            Decimal("210.36"),
            Decimal("588.4321767"),
            Decimal("277.12"),
            Decimal("641.2666667"),
        ),
        OzonAverageLogisticsBand(
            Decimal("70"),
            Decimal("228.04"),
            Decimal("636.0645724"),
            Decimal("317.88"),
            Decimal("681.0718447"),
        ),
        OzonAverageLogisticsBand(
            Decimal("80"), Decimal("254.64"), Decimal("663.245509"), Decimal("352.28"), Decimal("691.8581907")
        ),
        OzonAverageLogisticsBand(
            Decimal("90"),
            Decimal("291.44"),
            Decimal("694.3693046"),
            Decimal("401.48"),
            Decimal("758.8666667"),
        ),
        OzonAverageLogisticsBand(
            Decimal("100"),
            Decimal("312.96"),
            Decimal("709.0448179"),
            Decimal("449.72"),
            Decimal("751.1340996"),
        ),
        OzonAverageLogisticsBand(
            Decimal("125"), Decimal("369.8"), Decimal("729.9885932"), Decimal("518"), Decimal("755.6647059")
        ),
        OzonAverageLogisticsBand(
            Decimal("150"),
            Decimal("413.08"),
            Decimal("751.6208791"),
            Decimal("605.84"),
            Decimal("774.2169811"),
        ),
        OzonAverageLogisticsBand(
            Decimal("175"), Decimal("507.28"), Decimal("798.808"), Decimal("694.88"), Decimal("829.9866667")
        ),
        OzonAverageLogisticsBand(
            Decimal("200"),
            Decimal("561.64"),
            Decimal("811.0588235"),
            Decimal("797.04"),
            Decimal("880.8958333"),
        ),
    )


OZON_NEW_PRODUCT_LOGISTICS: Final = OzonNewProductLogisticsConfig()


class OzonStorageState(StrEnum):
    AVAILABLE = "available"
    INSUFFICIENT = "insufficient"
    PARTIAL = "partial"


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonStorageConfig:
    window_days: int = OZON_FBO_COST_WINDOW_DAYS
    formula_version: int = 2
    run_hour_msk: int = 6
    alignment_tolerance_seconds: int = 1
    create_path: str = "/v1/report/placement/by-products/create"
    info_path: str = "/v1/report/info"
    accrual_path: str = "/v1/finance/accrual/by-day"
    posting_path: str = "/v2/posting/fbo/get"
    report_type: str = "seller_placement_by_products"
    pending_statuses: tuple[str, ...] = ("waiting", "processing")
    success_status: str = "success"
    failed_status: str = "failed"
    poll_attempts: int = 12
    poll_seconds: int = 10
    max_report_attempts: int = 3
    max_accrual_pages: int = 1_000
    max_download_bytes: int = 50_000_000
    max_unpacked_bytes: int = 300_000_000
    max_rows: int = 1_000_000
    download_domains: tuple[str, ...] = ("ozone.ru", "ozon.ru")
    lock_prefix: str = "ozon-storage:"
    currency: str = "RUB"
    fbo_schema: str = "fbo"
    excel_epoch: str = "1899-12-30"
    xml_namespace: str = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    date_header: str = "Дата"
    sku_header: str = "SKU"
    article_header: str = "Артикул"
    cost_header: str = "Начисленная стоимость размещения"


OZON_STORAGE: Final = OzonStorageConfig()


class OzonRoiCode(StrEnum):
    A = "A"
    B = "B"
    C = "C"
    D = "D"
    F = "F"
    NEW = "NEW"
    U = "U"


class OzonBuyoutState(StrEnum):
    AVAILABLE = "available"
    MISSING = "missing"
    PARTIAL = "partial"


class OzonBuyoutError(StrEnum):
    INCOMPLETE_COVERAGE = "incomplete_order_coverage"


class OzonReturnSchema(StrEnum):
    FBO = "FBO"
    FBS = "FBS"


class OzonScenarioBasis(StrEnum):
    PERCENT = "percent"
    AMOUNT = "amount"


class OzonAdvertisingBasis(StrEnum):
    PERCENT = "percent"
    PER_UNIT = "per_unit"
    AMOUNT = "amount"


class OzonCalculatorTarget(StrEnum):
    ROI = "roi"
    MARGIN = "margin"
    MARGIN_PERCENT = "margin_percent"


class OzonScenarioField(StrEnum):
    OTHER_SPEND = "other_spend"
    ORDERS_COUNT = "orders_count"
    COMMISSION_AMOUNT = "commission_amount"
    LOGISTICS_AMOUNT = "logistics_amount"
    ADVERTISING_AMOUNT = "advertising_amount"
    SELLER_PRICE = "seller_price"
    BUYER_PRICE = "buyer_price"
    WALLET_PRICE = "wallet_price"
    TURNOVER = "turnover"
    BUYOUT = "buyout_percent"
    CLICK_SPEND = "click_spend"
    CLICK_PER_UNIT = "click_per_unit"
    CLICK_DRR = "click_drr"
    ORDER_SPEND = "order_spend"
    ORDER_PER_UNIT = "order_per_unit"
    ORDER_DRR = "order_drr"
    TOTAL_DRR = "total_drr"
    PURCHASE = "purchase"
    FULFILLMENT = "fulfillment"
    STORAGE = "storage_amount"
    ACQUIRING_PERCENT = "acquiring_percent"
    ACQUIRING_AMOUNT = "acquiring_amount"
    TEAM_PERCENT = "team_percent"
    TEAM_AMOUNT = "team_amount"
    UNALLOCATED_PERCENT = "unallocated_percent"
    UNALLOCATED_AMOUNT = "unallocated_amount"
    VAT_PERCENT = "vat_percent"
    VAT_AMOUNT = "vat_amount"
    USN_PERCENT = "usn_percent"
    USN_AMOUNT = "usn_amount"


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonScenarioConfig:
    advertising_days: int = 7
    max_money: int = 1_000_000_000_000
    number_max_digits: int = 40
    number_decimal_places: int = 24
    percent_factor: int = 100
    money_quantum: str = "0.01"
    percent_quantum: str = "0.00000001"
    max_edits: int = 100
    target_max_price: int = 1_000_000_000
    price_scale: int = 100
    signed_fields: tuple[OzonScenarioField, ...] = (
        OzonScenarioField.OTHER_SPEND,
        OzonScenarioField.LOGISTICS_AMOUNT,
        OzonScenarioField.ADVERTISING_AMOUNT,
        OzonScenarioField.STORAGE,
        OzonScenarioField.CLICK_SPEND,
        OzonScenarioField.CLICK_PER_UNIT,
        OzonScenarioField.CLICK_DRR,
        OzonScenarioField.ORDER_SPEND,
        OzonScenarioField.ORDER_PER_UNIT,
        OzonScenarioField.ORDER_DRR,
        OzonScenarioField.TOTAL_DRR,
    )
    bounded_percent_fields: tuple[OzonScenarioField, ...] = (
        OzonScenarioField.BUYOUT,
        OzonScenarioField.ACQUIRING_PERCENT,
        OzonScenarioField.TEAM_PERCENT,
        OzonScenarioField.UNALLOCATED_PERCENT,
        OzonScenarioField.VAT_PERCENT,
        OzonScenarioField.USN_PERCENT,
    )


OZON_SCENARIO: Final = OzonScenarioConfig()


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonMarginConfig:
    version: int = 1
    formula_version: int = 2
    interval_seconds: int = 3600
    lock_prefix: str = "ozon_margin:"
    expense_fields: tuple[str, ...] = (
        "purchase",
        "fulfillment",
        "commission_amount",
        "logistics_amount",
        "storage_amount",
        "advertising_amount",
        "acquiring_amount",
        "team_amount",
        "unallocated_amount",
        "vat_amount",
        "usn_amount",
    )
    snapshot_missing: str = "snapshot"
    orders_missing: str = "orders_count"
    buyout_missing: str = "buyout_percent"
    advertising_missing: str = "advertising_spend"
    no_buyouts: str = "no_expected_buyouts"
    orders_partial: str = "orders_partial"
    advertising_partial: str = "advertising_partial"
    sources_stale: str = "sources_stale"
    logistics_partial: str = "logistics_partial"
    logistics_estimated: str = "logistics_estimated"
    storage_estimated: str = "storage_estimated"
    storage_partial: str = "storage_partial"
    buyout_default: str = "buyout_default"
    buyout_partial: str = "buyout_partial"


OZON_MARGIN: Final = OzonMarginConfig()


class OzonCalendarField(StrEnum):
    SELLER_PRICE = "seller_price"
    PURCHASE = "purchase"
    FULFILLMENT = "fulfillment"
    COMMISSION = "commission_amount"
    LOGISTICS = "logistics_amount"
    STORAGE = "storage_amount"
    ACQUIRING = "acquiring_amount"
    TEAM = "team_amount"
    UNALLOCATED = "unallocated_amount"
    VAT = "vat_amount"
    USN = "usn_amount"
    BUYOUT = "buyout_percent"


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonCalendarConfig:
    records_table: str = "economics_daily"
    page_sizes: tuple[int, ...] = (20, 50, 100)
    default_page_size: int = 50
    article_max_length: int = 500
    reason_min_length: int = 3
    reason_max_length: int = 2000
    signed_fields: tuple[OzonCalendarField, ...] = (OzonCalendarField.LOGISTICS, OzonCalendarField.STORAGE)


OZON_CALENDAR: Final = OzonCalendarConfig()


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonCabinetConfig:
    legacy_buyout_formula_version: int = 1
    all_cancellations_buyout_version: int = 2
    buyout_formula_version: int = 3
    percent_factor: int = 100
    percent_precision: int = 2
    default_period_days: int = OZON_FBO_COST_WINDOW_DAYS
    max_period_days: int = 90
    interval_seconds: int = 14_400
    lock_prefix: str = "ozon_buyout:"
    max_roi_percent: int = 1_000_000
    default_roi_percent: float = 50
    roi_by_code: tuple[tuple[OzonRoiCode, float], ...] = (
        (OzonRoiCode.A, 20),
        (OzonRoiCode.B, 30),
        (OzonRoiCode.C, 50),
        (OzonRoiCode.D, 0),
        (OzonRoiCode.F, 50),
        (OzonRoiCode.NEW, 50),
        (OzonRoiCode.U, 20),
    )


OZON_CABINET: Final = OzonCabinetConfig()


class OzonBuyoutStage(StrEnum):
    PRODUCT_PRIMARY = "product_primary"
    PRODUCT_BACKUP = "product_backup"
    CATEGORY_PRIMARY = "category_primary"
    CATEGORY_BACKUP = "category_backup"
    CABINET_DEFAULT = "cabinet_default"
    MISSING = "missing"


class OzonCancellationStage(StrEnum):
    BEFORE_DELIVERY = "before_delivery"
    AFTER_HANDOFF = "after_handoff"
    UNKNOWN = "unknown"


class OzonCancellationEvidence(StrEnum):
    VERIFIED_EVENT = "verified_event"
    FBS_MARKER_AND_ACCEPTANCE = "fbs_marker_and_acceptance"
    FBS_MARKER_AND_RETURN = "fbs_marker_and_return"
    FBS_MARKER_UNCONFIRMED = "fbs_marker_unconfirmed"
    ABSENT = "absent"


class OzonUnifiedBuyoutIssue(StrEnum):
    ORDER_DAYS_MISSING = "order_days_missing"
    ORDER_CONFLICT = "order_conflict"
    CANCELLATION_STAGE_UNKNOWN = "cancellation_stage_unknown"
    RETURNS_INCOMPLETE = "returns_incomplete"
    RETURN_UNMATCHED = "return_unmatched"
    RETURN_CONFLICT = "return_conflict"
    RETURNS_EXCEED_DELIVERED = "returns_exceed_delivered"
    CATEGORIES_INCOMPLETE = "categories_incomplete"
    CATEGORY_UNKNOWN = "category_unknown"
    MINIMUM_DELIVERIES = "minimum_deliveries"


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonUnifiedBuyoutConfig:
    formula_version: int = 3
    backup_period_days: int = 60
    minimum_delivered_units: int = 10
    file_format_version: int = 1
    capture_interval: float = 0.8
    cancellation_return_type: str = "Cancellation"
    in_transit_statuses: frozenset[str] = frozenset(
        {
            "acceptance_in_progress",
            "arbitration",
            "awaiting_approve",
            "awaiting_deliver",
            "awaiting_packaging",
            "awaiting_passport_data",
            "awaiting_registration",
            "client_arbitration",
            "delivering",
            "driver_pickup",
            "sent_by_seller",
        }
    )


OZON_UNIFIED_BUYOUT: Final = OzonUnifiedBuyoutConfig()


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonStockAnalyticsConfig:
    path: str = "/v1/analytics/stocks"
    fbs_return_tag: str = "FBS_RETURN"
    sku_batch_size: int = 100
    request_attempts: int = 8
    minimum_interval_seconds: float = 1.5
    retry_base_seconds: float = 5.0
    retry_max_seconds: float = 60.0


OZON_STOCK_ANALYTICS: Final = OzonStockAnalyticsConfig()


class OzonPriceField(StrEnum):
    BLACK = "black_price"
    GREEN = "green_price"
    BASE = "base_price"
    SELLER = "seller_price"


class OzonPriceState(StrEnum):
    AVAILABLE = "available"
    MISSING = "missing"
    CONFLICT = "conflict"
    ERROR = "error"


class OzonPriceSource(StrEnum):
    SELLER = "/v5/product/info/prices"
    PRODUCTS = "/v2/actions/products"
    CANDIDATES = "/v2/actions/candidates"


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonPricesConfig:
    actions_path: str = "/v1/actions"
    page_size: int = 1000
    action_page_size: int = 100
    max_pages: int = 20_000
    interval_seconds: int = 3600
    stale_seconds: int = 7200
    close_hour_msk: int = 0
    retry_delays_seconds: tuple[int, ...] = (60, 300, 900)
    lock_prefix: str = "ozon-prices:"
    seller_fields: tuple[OzonPriceField, ...] = (
        OzonPriceField.BASE,
        OzonPriceField.SELLER,
    )
    website_fields: tuple[OzonPriceField, ...] = (OzonPriceField.BLACK, OzonPriceField.GREEN)
    scheme: str = "FBO"
    website_schemes: tuple[OrderScheme, ...] = (OrderScheme.FBO, OrderScheme.FBS)
    visibility: str = "ALL"


OZON_PRICES: Final = OzonPricesConfig()


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonPriceChangesConfig:
    api: str = "/api/unit-economics-1c/ozon/prices"
    update_path: str = "/v1/product/import/prices"
    lock_prefix: str = "ozon-price-change:"
    read_page_size: int = 100
    history_limit: int = 10
    updates_per_hour: int = 10
    rate_window_seconds: int = 3600
    write_attempts: int = 1
    reason_max_length: int = 1000
    currency: str = "RUB"
    ruble_quantum: Decimal = Decimal("1")


OZON_PRICE_CHANGES: Final = OzonPriceChangesConfig()


class PriceConflict(StrEnum):
    PAIR = "pair_mismatch"
    OWNERS = "owner_conflict"
    JOURNALS = "journal_conflict"
    MISSING = "missing_operation"
    PAYLOAD = "invalid_payload"


class OzonPriceChangeState(StrEnum):
    CLOSED_UNCONFIRMED = "closed_unconfirmed"
    PARTIAL = "partial"
    PREPARED = "prepared"
    BLOCKED = "blocked"
    CHECKING = "checking"
    SENDING = "sending"
    VERIFYING = "verifying"
    UNCERTAIN = "uncertain"
    SUCCEEDED = "succeeded"
    REJECTED = "rejected"
    CHANGED = "changed"
    EXPIRED = "expired"
    UNCHANGED = "unchanged"
    FAILED = "failed"


class OzonPriceChangeIssue(StrEnum):
    VERIFICATION_TIMEOUT = "verification_timeout"
    MINIMUM_FIRST = "minimum_first"
    INCOMPLETE = "incomplete"
    PRICE_UNAVAILABLE = "price_unavailable"
    CURRENCY = "currency"
    MIN_PRICE = "min_price"
    OLD_PRICE = "old_price"
    QUARANTINED = "quarantined"
    FROZEN = "frozen"
    RATE_LIMIT = "rate_limit"
    ACCESS_DENIED = "access_denied"
    UNAVAILABLE = "unavailable"
    EXPIRED = "expired"
    CHANGED = "changed"
    REJECTED = "rejected"
    WRITE_UNCERTAIN = "write_uncertain"
    VERIFY_FAILED = "verify_failed"
    INTERRUPTED = "interrupted"


OZON_PRICE_CHANGE_PENDING: Final = (
    OzonPriceChangeState.CHECKING,
    OzonPriceChangeState.SENDING,
    OzonPriceChangeState.VERIFYING,
    OzonPriceChangeState.UNCERTAIN,
)


class OzonCommissionState(StrEnum):
    AVAILABLE = "available"
    MISSING = "missing"
    ERROR = "error"


class OzonCommissionInput(StrEnum):
    PERCENT = "percent"
    AMOUNT = "amount"


class OzonCalculatorCommissionMode(StrEnum):
    AUTOMATIC = "automatic"
    MANUAL = "manual"


class OzonPriceCalculatorField(StrEnum):
    BASE = "base_price"
    SELLER = "seller_price"
    BLACK = "black_price"
    GREEN = "green_price"
    SPP = "spp_percent"
    WALLET = "wallet_percent"
    COMMISSION_PERCENT = "commission_percent"
    COMMISSION_AMOUNT = "commission_amount"


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonPriceCalculatorConfig:
    max_edits: int = 64
    number_max_digits: int = 26
    number_decimal_places: int = 8
    price_fields: tuple[OzonPriceCalculatorField, ...] = (
        OzonPriceCalculatorField.BASE,
        OzonPriceCalculatorField.SELLER,
        OzonPriceCalculatorField.BLACK,
        OzonPriceCalculatorField.GREEN,
    )


OZON_PRICE_CALCULATOR: Final = OzonPriceCalculatorConfig()


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonCommissionsConfig:
    min_percent: int = 0
    max_percent: int = 100
    amount_max_digits: int = 18
    amount_decimal_places: int = 6
    money_quantum: str = "0.01"
    percent_quantum: str = "0.00000001"


OZON_COMMISSIONS: Final = OzonCommissionsConfig()


@dataclass(frozen=True, slots=True, kw_only=True)
class OrderNormalizationConfig:
    default_currency: str = "RUB"
    amount_decimal_places: int = 2
    delivered_statuses: frozenset[str] = frozenset(("delivered", "completed"))
    cancellation_status_marker: str = "cancel"
    date_formats: tuple[str, ...] = ("%d-%m-%Y %H:%M:%S", "%d-%m-%Y")
    issue_date_format: str = "%d.%m"
    legacy_default_quantity: int = 1
    legacy_order_key_prefix: str = "ozon-row-"


ORDER_NORMALIZATION: Final = OrderNormalizationConfig()


@dataclass(frozen=True, slots=True, kw_only=True)
class HttpConfig:
    retry_backoff_multiplier: int = 2
    retry_jitter_max_seconds: float = 1.5
    max_keepalive_connections: int = 20


HTTP: Final = HttpConfig()


class OzonReservationState(StrEnum):
    RESERVED = "reserved"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    UNCERTAIN = "uncertain"
    RESOLVED = "resolved"


class OzonRatePolicy(StrEnum):
    ADAPTIVE = "adaptive"
    RETRY_AFTER = "retry_after"


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonApiLimitsConfig:
    coordination_scope: str = "coordination"
    legacy_scope_prefix: str = "legacy:"
    aggregate_budget_scope_prefix: str = "aggregate-budget:v1:"
    budget_cleanup_scope: str = "budget-cleanup"
    budget_retention_days: int = 30
    budget_store_time_index: str = "idx_ozon_budget_store_time"
    legacy_batch_size: int = 400
    seller_scope_prefix: str = "seller:"
    method_scope_prefix: str = "seller-method:"
    performance_scope_prefix: str = "performance:"
    remaining_header: str = "Ratelimit-Remaining"
    retry_header: str = "Retry-After"
    window_seconds: int = 86_400
    seller_requests_per_second: int = 50
    performance_requests_per_day: int = 100_000
    performance_exports_per_day: int = 2_000
    exports_per_active_campaign: int = 240
    organization_active_reports: int = 5
    report_max_days: int = 62
    running_campaign_state: str = "CAMPAIGN_STATE_RUNNING"
    lease_seconds: int = 1_020
    queue_poll_seconds: float = 0.25
    minimum_retry_seconds: float = 2
    maximum_spacing_seconds: float = 120
    seller_maximum_backoff_seconds: float = 30
    successes_before_decrease: int = 10
    spacing_decrease_factor: float = 0.9


OZON_API_LIMITS: Final = OzonApiLimitsConfig()


class OzonReportGroup(StrEnum):
    PRODUCT = "product"
    SUBJECT = "subject"


class OzonReportRowKind(StrEnum):
    PRODUCT = "product"
    CATEGORY = "category"


class OzonTargetIssue(StrEnum):
    PURCHASE = "purchase_required"
    PRICES = "prices_required"
    PARAMETERS = "parameters_required"
    UNREACHABLE = "target_unreachable"
    PARTIAL = "partial_sources"


class OzonCacheRefreshCause(StrEnum):
    CACHE_MISS = "cache_miss"
    VERSION_REQUEST = "version_request"
    REFRESH_INTERVAL = "refresh_interval"
    SOURCE_REVISION = "source_revision"
    CABINET_SETTINGS = "cabinet_settings_changed"
    TARGET_SETTINGS = "target_settings_changed"


class OzonCacheBuildResult(StrEnum):
    FAILED = "failed"
    INVALIDATED = "invalidated"
    CANCELLED = "cancelled"
    OVERSIZED = "oversized"
    NOT_RETAINED = "not_retained"


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonReportsConfig:
    identity_stream_slots: int = 2
    identity_stream_chunk: int = 256 << 10
    identity_stream_timeout: int = 120
    scoped_revision_slots: int = 4
    report_refresh_seconds: int = 4 * TIME.seconds_per_hour
    report_probe_seconds: int = 5
    report_retry_seconds: int = 30
    report_watch_seconds: int = 300
    publication_retention_days: int = 2
    history_cache_entries: int = 256
    history_cache_bytes: int = 2 << 20
    history_cache_entry_bytes: int = 128 << 10
    profit_cache_entries: int = 32
    profit_cache_bytes: int = 4 << 20
    profit_cache_entry_bytes: int = 1 << 20
    api: str = "/api/unit-economics-1c/ozon/reports"
    pages: str = "/sales/unit-economics-1c/ozon/reports"
    default_page_size: int = 50
    max_page_size: int = 100
    addressed_period_days: int = 14
    scope_limit: int = 10
    price_scale: int = 100
    max_price: int = 1_000_000_000
    columns_path: str = "static/economics/ozon/report-columns.json"


OZON_REPORTS: Final = OzonReportsConfig()


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonTariffsConfig:
    category_tree_path: str = "/v1/description-category/tree"
    language: str = "RU"
    first_price_limit: int = 100
    second_price_limit: int = 300
    first_price_percent: int = 17
    second_price_percent: int = 23
    source_host: str = "cdn.ozone.ru"
    source_page: str = (
        "https://seller-edu.ozon.ru/libra/commissions-tariffs/commissions-tariffs-ozon/komissii-tovary-uslugi"
    )
    workbook_header_rows: int = 2
    rate_quantum: str = "0.00000001"


OZON_TARIFFS: Final = OzonTariffsConfig()


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonReferenceCacheConfig:
    slots: int = 8
    queue: int = 24
    waiters: int = 96
    scope_limit: int = 12
    lock_stripes: int = 32
    category_entries: int = 4096
    category_bytes: int = 2 << 20
    category_entry_bytes: int = 8 << 10
    tree_entries: int = 16
    tree_bytes: int = 24 << 20
    tree_entry_bytes: int = 6 << 20
    related_entries: int = 16
    related_bytes: int = 2 << 20
    related_entry_bytes: int = 512 << 10
    promotion_bytes: int = 2 << 20
    promotion_entry_bytes: int = 256 << 10
    entry_overhead_bytes: int = 256


OZON_REFERENCE_CACHE: Final = OzonReferenceCacheConfig()


@dataclass(frozen=True, slots=True, kw_only=True)
class DatabaseConfig:
    postgres_driver: str = "postgresql"
    postgres_async_driver: str = "postgresql+asyncpg"
    sqlite_async_driver: str = "sqlite+aiosqlite"
    product_key_batch_size: int = 400


DATABASE: Final = DatabaseConfig()


class AdvertisingKind(StrEnum):
    CPC = "cpc"
    CPO_SELECTED = "cpo_selected"
    CPO_ALL = "cpo_all"
    CPO_COMBO = "cpo_combo"
    BANNER = "banner"
    VIDEO = "video"
    BRAND_SHELF = "brand_shelf"
    BLOGGER = "blogger"
    VK = "vk"
    OTHER = "other"


class AdvertisingSource(StrEnum):
    CPC = "cpc"
    CAMPAIGNS = "campaigns"
    SELECTED = "selected"
    ALL_PRODUCTS = "all_products"


class AdvertisingState(StrEnum):
    READY = "ready"
    MISSING = "missing"
    ERROR = "error"
    UNSUPPORTED = "unsupported"
    PARTIAL = "partial"
    NO_CREDENTIALS = "no_credentials"


class AdvertisingAllocation(StrEnum):
    DIRECT = "direct"
    EQUAL = "equal"
    UNALLOCATED = "unallocated"


class AdvertisingDailyLoadState(StrEnum):
    READY = "ready"
    REVIEW = "needs_review"
    ERROR = "error"


class AdvertisingError(StrEnum):
    PREVIOUS_ARTICLE_MISSING = "previous_article_missing"
    INVALID_AMOUNT = "invalid_advertising_amount"
    INVALID_COUNTER = "invalid_advertising_counter"
    INVALID_DATE = "invalid_advertising_date"
    INVALID_PERIOD = "invalid_advertising_period"
    NETWORK = "performance_network_error"
    HTTP = "performance_http_error"
    CAMPAIGN_NOT_FOUND = "performance_campaign_not_found"
    AUTHENTICATION = "performance_authentication_failed"
    PERMISSION = "performance_permission_denied"
    DAILY_LIMIT = "performance_daily_limit"
    ACTIVE_LIMIT = "performance_active_limit"
    RATE_LIMIT = "performance_rate_limit"
    ATTEMPTS_EXHAUSTED = "performance_attempts_exhausted"
    PAGINATION_REPEATED = "campaign_pagination_repeated"
    PAGINATION_LIMIT = "campaign_pagination_limit"
    REPORT_FAILED = "performance_report_failed"
    REPORT_TIMEOUT = "performance_report_timeout"
    CAMPAIGN_DATE_OUTSIDE_PERIOD = "campaign_date_outside_period"
    INVENTORY_INCOMPLETE = "campaign_inventory_incomplete"
    REPORT_INCOMPLETE = "campaign_report_incomplete"
    CAMPAIGN_LIMIT = "campaign_limit_exceeded"
    REPORT_MISSING_EXPENSES = "campaign_report_missing_expenses"
    HISTORICAL_CAMPAIGN_ABSENT = "historical_campaign_absent"
    UNKNOWN_CPO_SOURCE = "unknown_cpo_order_source"
    DATE_OUTSIDE_PERIOD = "advertising_date_outside_period"
    ALLOCATION_PRECISION = "advertising_allocation_precision"
    INVALID_RESPONSE = "invalid_performance_response"
    SYNC_FAILED = "advertising_sync_failed"
    STORES_FAILED = "advertising_stores_failed"


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonAdvertisingConfig:
    cache_signal_poll_seconds: float = 1.0
    max_bound_report_versions: int = 64
    missing_campaign_message: str = "кампания не найдена"
    optional_campaign_sources: frozenset[tuple[str, AdvertisingSource]] = frozenset(
        (("toyka", AdvertisingSource.ALL_PRODUCTS),)
    )
    legacy_health_scope: str = "ozon_advertising"
    base_url: str = "https://api-performance.ozon.ru"
    token_path: str = "/api/client/token"
    campaigns_path: str = "/api/client/campaign"
    daily_path: str = "/api/client/statistics/daily/json"
    products_path: str = "/api/client/statistics/products/sku"
    statistics_path: str = "/api/client/statistics/json"
    selected_path: str = "/api/client/statistic/orders/generate/json"
    all_products_path: str = "/api/client/statistics/all_sku_promo/orders/generate/json"
    status_path: str = "/api/client/statistics/{uuid}"
    download_path: str = "/api/client/statistics/report"
    grant_type: str = "client_credentials"
    date_group: str = "DATE"
    ready_report: str = "OK"
    failed_report: str = "ERROR"
    pending_reports: frozenset[str] = frozenset(("NOT_STARTED", "IN_PROGRESS"))
    cpc_payment: str = "CPC"
    sku_type: str = "SKU"
    selected_type: str = "SEARCH_PROMO"
    all_type: str = "ALL_SKU_PROMO"
    banner_type: str = "BANNER"
    video_type: str = "VIDEO_BANNER"
    brand_type: str = "BRAND_SHELF"
    blogger_type: str = "REF_BLOGGER"
    vk_type: str = "REF_VK"
    combo_source: str = "Кампания за клики"
    selected_source: str = "Оплата за заказ"
    date_format: str = "%d.%m.%Y"
    money_quantum: str = "0.01"
    period_days: int = 7
    percent_factor: int = 100
    page_size: int = 100
    max_pages: int = 1000
    campaigns_per_report: int = 10
    request_spacing_seconds: float = 1.2
    poll_seconds: float = 3
    max_poll_seconds: float = 30
    report_timeout_seconds: int = 900
    attempts: int = 4
    backoff_seconds: float = 3
    token_margin_seconds: int = 30
    run_hour_msk: int = 4
    run_minute_msk: int = 30
    retry_delays_seconds: tuple[int, ...] = (60, 300, 900)
    quota_pause_seconds: int = 86_400
    daily_limit_markers: tuple[str, ...] = ("дневной лимит", "суточный лимит", "daily limit")
    active_limit_markers: tuple[str, ...] = ("лимит активных запросов", "active requests limit")
    lock_prefix: str = "ozon-performance-breakdown:"
    interval_seconds: int = 1800
    intraday_sources: tuple[AdvertisingSource, ...] = (
        AdvertisingSource.CPC,
        AdvertisingSource.SELECTED,
        AdvertisingSource.ALL_PRODUCTS,
    )
    click_kinds: tuple[AdvertisingKind, ...] = (AdvertisingKind.CPC,)
    order_kinds: tuple[AdvertisingKind, ...] = (
        AdvertisingKind.CPO_SELECTED,
        AdvertisingKind.CPO_ALL,
        AdvertisingKind.CPO_COMBO,
    )
    required_spend_kinds: tuple[AdvertisingKind, ...] = click_kinds + order_kinds

    @property
    def aggregate_report_paths(self) -> tuple[str, ...]:
        return self.selected_path, self.all_products_path, self.daily_path


OZON_ADVERTISING: Final = OzonAdvertisingConfig()


@dataclass(frozen=True, slots=True, kw_only=True)
class LockConfig:
    namespace: str = "checkstock-sync:"
    directory: str = ".sync-locks"
    file_suffix: str = ".lock"
    postgres_key_bytes: int = 8
    postgres_byte_order: Literal["little", "big"] = "big"
    file_length_bytes: int = 1
    initialization_name: str = "application_initialization"
    background_indexes_name: str = "background_query_indexes"
    retry_seconds: float = 1.0


LOCKS: Final = LockConfig()


@dataclass(frozen=True, slots=True, kw_only=True)
class SchedulerConfig:
    poll_seconds: int = 60
    error_retry_seconds: int = 60
    min_delay_seconds: int = 1
    heartbeat_interval_seconds: int = 10
    heartbeat_max_age_seconds: int = 60
    heartbeat_clock_skew_seconds: int = 5
    heartbeat_filename: str = "scheduler-heartbeat.json"
    job_run_retention_days: int = 30
    session_cleanup_hour_msk: int = 3
    initialization_retry_seconds: int = 1
    max_error_length: int = 12_000
    legacy_store_error_boundary: str = r"(?:^|; )([\w-]+): "
    wb_funnel_weekly_metrics_interval_seconds: int = 4 * TIME.seconds_per_hour


SCHEDULER: Final = SchedulerConfig()


@dataclass(frozen=True, slots=True, kw_only=True)
class ScheduleTexts:
    every_day: str = "Каждые сутки"
    every_hour: str = "Каждый час"
    every_minute: str = "Каждую минуту"
    days_template: str = "Каждые {days} сут."
    hours_template: str = "Каждые {hours} ч."
    minutes_template: str = "Каждые {minutes} мин."
    seconds_template: str = "Каждые {seconds} сек."
    daily_template: str = "Ежедневно в {hour:02d}:00"
    daily_msk_template: str = "Ежедневно в {hour:02d}:00 МСК"
    ftp_template: str = (
        "Ежедневно с {start_hour:02d}:{start_minute:02d} до {deadline_hour:02d}:00 МСК; "
        "повтор каждые {retry_minutes} мин. при ошибке"
    )
    required_error: str = "Не указано расписание задачи {name}."


SCHEDULE_TEXTS: Final = ScheduleTexts()


@dataclass(frozen=True, slots=True, kw_only=True)
class InboundScheduleConstants:
    claim_cooldown_seconds: int = 60
    lease_hours: int = 2
    stale_after_seconds: int = 93_600
    alignment_tolerance_seconds: int = 1
    description: str = "Регулярно, по умолчанию каждые 30 минут"


INBOUND_SCHEDULE: Final = InboundScheduleConstants()


@dataclass(frozen=True, slots=True, kw_only=True)
class EphemeridesStockSchedule:
    weekday: int = 0
    hour: int = 0
    minute: int = 5
    days: int = 7
    retry_delays: tuple[int, ...] = (300, 1_800, 3_600)


EPHEMERIDES_STOCK_SCHEDULE: Final = EphemeridesStockSchedule()


class BackupIssue(StrEnum):
    CONFIGURATION = "backup_configuration"
    SOURCE = "backup_source_unavailable"
    DUMP = "backup_dump_failed"
    CREDENTIALS = "backup_credentials"
    GOOGLE = "backup_google_error"
    FOLDER = "backup_folder_unavailable"
    INTEGRITY = "backup_checksum_mismatch"
    SESSION = "backup_upload_interrupted"


@dataclass(frozen=True, slots=True, kw_only=True)
class DatabaseBackupConstants:
    hour_msk: int = 8
    chunk_bytes: int = 8 * 1024 * 1024
    hash_chunk_bytes: int = 1024 * 1024
    token_seconds: int = 3600
    token_refresh_seconds: int = 60
    retry_seconds: tuple[int, ...] = (2, 5, 15)
    job_retry_seconds: tuple[int, ...] = (300, 900, 3600)
    token_url: str = "https://oauth2.googleapis.com/token"
    token_grant: str = "urn:ietf:params:oauth:grant-type:jwt-bearer"
    scope: str = "https://www.googleapis.com/auth/drive"
    api_url: str = "https://www.googleapis.com/drive/v3"
    upload_url: str = "https://www.googleapis.com/upload/drive/v3/files"
    folder_mime: str = "application/vnd.google-apps.folder"
    file_fields: str = "id,name,size,md5Checksum,webViewLink"


DATABASE_BACKUP: Final = DatabaseBackupConstants()


class OzonAnalyticsCommentKind(StrEnum):
    COMPETITOR = "competitor"
    DECISION = "decision"
    NEXT = "next"


class OzonAnalyticsRunState(StrEnum):
    RUNNING = "running"
    DEFERRED = "deferred"
    FAILED = "failed"
    COMPLETE = "complete"


class OzonAnalyticsReason(StrEnum):
    MISSING_SOURCE = "missing_source"
    SUBSCRIPTION_REQUIRED = "subscription_required"
    PARTIAL = "partial"
    STALE = "stale"
    NOT_CONFIGURED = "not_configured"
    OBSERVED = "observed"
    PROVISIONAL = "provisional"
    TRANSPORT_ERROR = "transport_error"
    RATE_LIMITED = "rate_limited"
    QUOTA_DEFERRED = "quota_deferred"
    CREDENTIALS_ERROR = "credentials_error"
    ACCESS_DENIED = "access_denied"
    API_REJECTED = "api_rejected"
    MALFORMED_SOURCE = "malformed_source"
    MAPPING_CONFLICT = "mapping_conflict"
    REPEATED_PAGE = "repeated_page"
    RUN_DEFERRED = "run_deferred"
    LIMITER_REQUIRED = "limiter_required"
    INACTIVE_USER = "inactive_user"
    PRODUCT_NOT_FOUND = "product_not_found"
    NOTE_NOT_FOUND = "note_not_found"
    CURRENT_DAY_ONLY = "current_day_only"
    CURRENT_WEEK_ONLY = "current_week_only"
    INVALID_PERIOD = "invalid_period"
    INVALID_FORECAST = "invalid_forecast"
    WRITE_FAILED = "write_failed"
    CONFLICT = "conflict"


@dataclass(frozen=True, slots=True, kw_only=True)
class YandexOrdersConfig:
    programs: frozenset[str] = frozenset({"FBY", "FBS"})
    scope: str = "fby_fbs_v2"
    history_window_days: int = 7


YANDEX_ORDERS: Final = YandexOrdersConfig()


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonAnalyticsConfig:
    pages: str = "/analytics/ozon"
    api: str = "/api/analytics/ozon"
    analyzer_page: str = "/analytics/ozon/analyzer"
    analyzer_api: str = "/api/analytics/ozon/analyzer"
    analyzer_notes_api: str = "/api/analytics/ozon/analyzer/notes"
    forecast_settings_api: str = "/api/analytics/ozon/settings"
    metric_identity: str = "fullArticle"
    first_week: date = date(2000, 1, 3)
    first_sales_day: date = date(2000, 1, 1)
    week_days: int = 7
    traffic_days: int = 4
    history_weeks: int = 12
    decision_weeks: int = 6
    max_sales_days: int = 366
    text_max_length: int = 4000
    store_max_length: int = 100
    article_max_length: int = 200
    max_version: int = 2_147_483_646
    hours: int = 24
    max_d: float = 1_000_000
    percent_factor: int = 100
    money_precision: int = 2
    stock_days_precision: int = 1
    months_per_year: int = 12
    backfill_months: int = 3
    page_size: int = 1000
    page_attempts: int = 3
    max_source_rows: int = 1_000_000
    max_counter: int = 9_223_372_036_854_775_807
    max_response_bytes: int = 8_388_608
    daily_attempt_budget: int = 40
    budget_window_seconds: int = 86_400
    interval_seconds: int = 3600
    refresh_seconds: int = 21_600
    transit_max_age_seconds: int = 7200
    generation_max_age_seconds: int = 259_200
    run_attempt_budget: int = 8
    run_timeout_seconds: int = 600
    lease_grace_seconds: int = 60
    method_minimum_spacing_seconds: int = 60
    funnel_path: str = "/v1/analytics/data"
    seller_info_path: str = "/v1/seller/info"
    extended_subscriptions: tuple[str, ...] = ("PREMIUM_PLUS", "PREMIUM_PRO")
    funnel_dimensions: tuple[str, ...] = ("sku",)
    funnel_metrics: tuple[str, ...] = (
        "hits_tocart",
        "hits_view_pdp",
        "hits_view",
        "position_category",
        "conv_tocart_pdp",
    )
    funnel_morning_hour: int = 8
    funnel_morning_retries: tuple[int, ...] = (300, 900, 1800, 3600, 7200)
    product_stocks_path: str = "/v4/product/info/stocks"
    all_visibility: str = "ALL"
    source_timezone: str = "UTC"
    scalar_metric_fields: tuple[str, ...] = (
        "stock",
        "stockDays",
        "drr",
        "roi",
        "currentRoi",
        "previousPrice",
        "spend",
        "yesterdayDrr",
        "totalCtr",
        "rating",
        "goal",
        "dayGoal",
        "spp",
        "wallet",
        "price",
        "coeff",
        "fact",
        "plan",
        "forecast",
        "difference",
        "deviation",
    )
    indexed_metric_fields: tuple[str, ...] = ("impressions", "clicks", "ctr", "carts", "week")
    funnel_source: str = "funnel"
    transit_source: str = "transit"
    morning_queue: str = "morning"
    recent_queue: str = "recent"
    backfill_queue: str = "backfill"
    stock_weekday: int = 0
    stock_hour: int = 0
    stock_minute: int = 5
    sources_lock_prefix: str = "ozon-analytics-sources:"
    stock_lock_prefix: str = "ozon-analytics-stock:"
    subscription_markers: tuple[str, ...] = (
        "premium plus subscription is required",
        "requires premium plus subscription",
        "требуется подписка premium plus",
        "необходима подписка premium plus",
    )
    daily_quota_markers: tuple[str, ...] = (
        "daily request limit exceeded",
        "daily quota exceeded",
        "суточный лимит запросов исчерпан",
        "превышен суточный лимит запросов",
    )


OZON_ANALYTICS: Final = OzonAnalyticsConfig()


class ProcurementAdReason(StrEnum):
    NOT_ATTEMPTED = "not_attempted"
    MISSING = "unconfirmed"
    ERROR = "error"
    PRELIMINARY = "preliminary"
    STALE = "stale"
    UNALLOCATED = "unallocated"
    ABSENT = "historical_campaign_absent"
    CREDENTIALS = "no_credentials"


class ProcurementEvidenceSource(StrEnum):
    ARCHIVE = "archive"
    CORRECTION = "correction"


class ProcurementEconomicsReason(StrEnum):
    MISSING = "missing"
    FORMULA = "formula"
    WINDOW = "window"
    COVERAGE = "coverage"
    UNKNOWN_CANCELLATION = "unknown_cancellation"
    NO_SETTING = "no_setting"
    STORAGE_ZERO = "storage_zero"
    STORAGE_BUYOUT = "storage_buyout"
    STORAGE_ORDER = "storage_order"
    LOGISTICS = "logistics"
    CONFLICT = "conflict"


class OzonSourceIssue(StrEnum):
    INVALID_ID = "invalid_id"
    MISSING_ID = "missing_id"
    NO_CARD = "no_card"
    AMBIGUOUS_PRODUCT = "ambiguous_product"
    AMBIGUOUS_SKU = "ambiguous_sku"
    DUPLICATE_CONFLICT = "duplicate_conflict"
    EMPTY_CELL = "empty_cell"
    FORMULA_ERROR = "formula_error"
    INVALID_NUMBER = "invalid_number"
    MISSING_LINK = "missing_link"
    MISSING_ON_SHEETS = "missing_on_sheets"
    NO_SNAPSHOT = "no_snapshot"
    MISSING_CATALOG_ID = "missing_catalog_id"
    CHANGED_VALUES = "changed_values"
    MATCHED = "matched"


class ProcurementPriceIssue(StrEnum):
    AMBIGUOUS = "ambiguous"
    IDENTITY = "missing_identity"
    CONFLICT = "conflict"
    AMOUNT = "missing_amount"
    TIME = "missing_time"
    DATE = "wrong_day"


class ProcurementColumn(StrEnum):
    SKU = "B"
    PRODUCT = "C"
    SELLER = "E"
    STOREFRONT = "F"
    CARD = "G"
    BUYOUT = "H"
    MARGIN = "I"
    ROI = "J"
    PERCENT = "K"
    DISCOUNT = "L"
    DRR = "M"


class ProcurementIssue(StrEnum):
    JOB_BUSY = "procurement_busy"
    RETRIES = "scheduled_retries_pending"
    BUYOUT_DETAIL = "buyout_basis"
    CARRIED = "carried_price"
    PROVENANCE = "invalid_price_provenance"
    DISABLED = "publication_disabled"
    STALE = "stale_publication"
    IDENTITY_CONFLICT = "identity_conflict"
    PRICE_CONFLICT = "price_conflict"
    ECONOMICS_CONFLICT = "economics_conflict"
    PRODUCT_MISSING = "product_missing"
    ORDERS = "orders_incomplete"
    BUYOUT = "missing_buyout"
    CALCULATION = "missing_inputs"
    UNEXPLAINED = "unknown"
    AD_NOT_REQUIRED = "advertising_not_required"
    EMPTY_STORE = "empty_store"
    CAMPAIGN_ABSENT = "campaign_absent"
    RECOVERED = "recovered_partial"
    DESTINATION = "invalid_destination"
    SOURCE = "source_unavailable"
    REVISION = "source_revision_changed"
    PENDING = "advertising_pending"
    EMPTY = "empty_catalog"
    MISSING_PRICES = "missing_prices"
    MISSING_ECONOMICS = "missing_economics"
    DUPLICATE = "duplicate_product"
    IDENTITY = "invalid_identity"
    STAGING = "staging_failed"
    ROW_COUNT = "row_count_mismatch"
    CONTENT = "content_mismatch"
    PUBLISH = "publication_failed"
    UNKNOWN = "publication_unconfirmed"
    NEWER = "newer_version_exists"


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonProcurementConfig:
    legacy_price: str = "legacy"
    commission_field: str = "sales_percent_fbo"
    recovery_version: int = 1
    dash: str = "—"
    advertising_input: str = "advertising_amount"
    hour_msk: int = 5
    retry_delays: tuple[int, ...] = (60, 300, 900)
    pending_retry_seconds: int = 1800
    sheet_title: str = "ОзонRBM"
    stage_title: str = "_checkstock_ozon_procurement"
    marker_key: str = "checkstock_ozon_procurement"
    metadata_fields: str = (
        "spreadsheetId,properties(locale),sheets(properties(sheetId,title,sheetType,hidden,"
        "gridProperties(rowCount,columnCount)),merges,developerMetadata(metadataId,metadataKey,metadataValue))"
    )
    max_sheet_id: int = 2_147_483_647
    document_id: str = "1bbYq1_LywTzXUdkNefInpzWGoBLNMh38M6qf3o0Zz3s"
    sheet_id: int = 456853784
    locale: str = "ru_RU"
    header: tuple[str, ...] = (
        "УчетнаяЗапись",
        "SKU",
        "product_id",
        "offer_id",
        "ЦенаСУчетомАкций",
        "ЦенаВитрины",
        "ЦенаСКартой",
        "ПроцентВыкупа",
        "Маржа",
        "ROI",
        "Маржинальность",
        "ПроцентСоинвеста",
        "ДРР",
    )
    accounts: tuple[tuple[str, str], ...] = (
        ("trusthome", "ByTrustHome"),
        ("rockkiddo", "Роккидо"),
        ("rimili", "ХочуШар"),
        ("tris", "ТРИС"),
        ("gogol", "Гоголь"),
        ("sokoloff", "Соколофф"),
        ("toyka", "TOYKA"),
    )
    buyout_quantum: Decimal = Decimal("0.01")
    drr_quantum: Decimal = Decimal("0.01")
    spp_quantum: Decimal = Decimal("0.0001")
    max_id_digits: int = 15

    @property
    def width(self) -> int:
        return len(self.header)

    @property
    def legacy_width(self) -> int:
        return self.width - 1


OZON_PROCUREMENT: Final = OzonProcurementConfig()


@dataclass(frozen=True, slots=True, kw_only=True)
class JobCatalog:
    yandex_analytics_funnel: SyncJobMetadata = SyncJobMetadata(
        name="yandex_analytics_funnel_sync",
        title="Корзины Яндекс Маркета",
        description="Загружает дневные toCart по исходным датам отчётов Маркета, с отдельной полнотой и признаком предварительных данных.",
        schedule=None,
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.YANDEX_MARKET,),
    )
    yandex_customer_transit: SyncJobMetadata = SyncJobMetadata(
        name="yandex_customer_transit_sync",
        title="Возвраты от клиентов Яндекс Маркета",
        description="Сохраняет полный снимок возвратов FBY всех кампаний магазина; ошибка сохраняет последний успешный снимок.",
        schedule=None,
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.YANDEX_MARKET,),
    )
    yandex_ephemerides_stock: SyncJobMetadata = SyncJobMetadata(
        name="yandex_ephemerides_stock_snapshot",
        title="Недельный сток эфемерид ЯМ",
        description="Фиксирует сохранённые FBS, FBY, ФФ и возвраты один раз в понедельник после 00:05 МСК.",
        schedule="Понедельник, 00:05 МСК",
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.YANDEX_MARKET,),
    )
    database_backup: SyncJobMetadata = SyncJobMetadata(
        name="database_backup_google_drive",
        title="Резервная копия БД в Google Диск",
        description="Создаёт проверенную копию всей БД и загружает её в Google Диск. Облачные копии не удаляются.",
        schedule=None,
        scope=JobScope.GLOBAL,
        marketplaces=(),
        manual_run=True,
    )
    session_cleanup: SyncJobMetadata = SyncJobMetadata(
        name="session_cleanup",
        title="Очистка просроченных сессий",
        description="Удаляет записи сессий CheckStock с истёкшим сроком действия.",
        schedule=SCHEDULE_TEXTS.daily_msk_template.format(hour=SCHEDULER.session_cleanup_hour_msk),
        scope=JobScope.GLOBAL,
        marketplaces=(),
        manual_run=False,
    )
    google_stock_test: SyncJobMetadata = SyncJobMetadata(
        name="google_stock_test_export",
        title="Выгрузка в Google Таблицу — тест",
        description="Публикует остатки, возвраты от клиента и заказы за вычетом отмен в тестовую таблицу.",
        schedule=None,
        scope=JobScope.GLOBAL,
        marketplaces=(),
    )
    wb_standard_costs: SyncJobMetadata = SyncJobMetadata(
        name="wb_standard_costs_sync",
        title="WB: сравнение ИУ и без ИУ",
        description="Загружает реализацию, хранение, тарифы, комиссии и карточки за последние 7 завершённых дней. При ошибке сохраняет предыдущий отчёт.",
        schedule=None,
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.WB,),
    )
    wb_hourly_prices: SyncJobMetadata = SyncJobMetadata(
        name="wb_hourly_prices_sync",
        title="Почасовые цены витрины WB",
        description="Сохраняет фактические цены с СПП из карточек WB по всем товарам магазинов.",
        schedule=None,
        scope=JobScope.STORES,
        marketplaces=(),
    )
    wb_daily_prices: SyncJobMetadata = SyncJobMetadata(
        name="wb_daily_prices_close_00_msk",
        title="Дневные цены витрины WB",
        description="Сворачивает завершённые дни почасовой истории цен и удаляет перенесённые часы.",
        schedule="Ежедневно в 00:05 МСК",
        scope=JobScope.GLOBAL,
        marketplaces=(),
    )
    google_weeks: tuple[SyncJobMetadata, ...] = tuple(
        SyncJobMetadata(
            name=name,
            title=title,
            description="Обновляет неделю, недельные заказы, историю остатков и фиксирует формулы выбранной площадки.",
            schedule=None,
            scope=JobScope.GLOBAL,
            marketplaces=(marketplace,),
            manual_run=False,
        )
        for marketplace, name, title in (
            (Marketplace.WB, "google_week_update", "Автообновление недели WB"),
            (Marketplace.OZON, "google_week_update_ozon", "Автообновление недели Ozon"),
            (Marketplace.YANDEX_MARKET, "google_week_update_yandex", "Автообновление недели Яндекс Маркета"),
        )
    )
    wb_customer_transit: SyncJobMetadata = SyncJobMetadata(
        name="wb_customer_transit_sync",
        title="Возвраты WB в пути",
        description="Сохраняет остатки в пути от покупателей для эфемерид, отдельно от складских остатков.",
        schedule="Каждые 4 часа",
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.WB,),
        manual_run=True,
    )
    wb_ephemerides_stock: SyncJobMetadata = SyncJobMetadata(
        name="wb_ephemerides_stock_snapshot",
        title="Недельный сток эфемерид WB",
        description="Фиксирует сохранённые FBS, FBO и возвраты на неделю только для эфемерид. Снимок не перезаписывается.",
        schedule="По понедельникам в 00:05 МСК",
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.WB,),
        manual_run=False,
    )
    catalog: SyncJobMetadata = SyncJobMetadata(
        name="catalog_sync",
        title="Каталоги товаров",
        description="Обновляет карточки и привязки товаров WB, Ozon и Яндекс Маркета.",
        schedule=None,
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(
            Marketplace.WB,
            Marketplace.OZON,
            Marketplace.YANDEX_MARKET,
        ),
        manual_run=True,
    )
    stock: SyncJobMetadata = SyncJobMetadata(
        name="stock_sync",
        title="Остатки маркетплейсов",
        description="Загружает актуальные остатки по всем магазинам и маркетплейсам.",
        schedule=None,
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(
            Marketplace.WB,
            Marketplace.OZON,
            Marketplace.YANDEX_MARKET,
        ),
        manual_run=True,
    )
    inbound_supplies: SyncJobMetadata = SyncJobMetadata(
        name="inbound_supplies_sync",
        title="Поставки на склады маркетплейсов",
        description="Загружает поставки FBW, FBO и FBY, их товары, статусы и результаты приёмки по каждому магазину.",
        schedule=INBOUND_SCHEDULE.description,
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.WB, Marketplace.OZON, Marketplace.YANDEX_MARKET),
    )
    supply_arrivals: SyncJobMetadata = SyncJobMetadata(
        name="supply_arrivals_sync",
        title="Табло поставок из Google Таблицы",
        description="Загружает реестр грузов, план прихода, группы, объём, вес и короба.",
        schedule=None,
        scope=JobScope.GLOBAL,
        marketplaces=(),
        manual_run=True,
    )
    wb_advertising: SyncJobMetadata = SyncJobMetadata(
        name="wb_advertising_sync",
        title="Реклама WB",
        description="Обновляет кампании, расходы, показы и клики Wildberries.",
        schedule=None,
        scope=JobScope.STORES,
        marketplaces=(),
        manual_run=True,
    )
    wb_funnel_orders: SyncJobMetadata = SyncJobMetadata(
        name="wb_funnel_orders_sync",
        title="Воронка продаж WB",
        description="Загружает заказы, сумму заказов и конверсии из воронки продаж.",
        schedule=None,
        scope=JobScope.STORES,
        marketplaces=(),
        manual_run=True,
    )
    yandex_orders: SyncJobMetadata = SyncJobMetadata(
        name="yandex_orders_sync",
        title="Заказы Яндекс Маркета",
        description="Обновляет заказы ЯМ за сегодня и 6 предыдущих дней, сохраняя историю для расчётов.",
        schedule=None,
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.YANDEX_MARKET,),
        manual_run=True,
    )
    yandex_economics: SyncJobMetadata = SyncJobMetadata(
        name="yandex_economics_sync",
        title="Тарифы и экономика Яндекс Маркета",
        description="Обновляет тарифы API, сохраняет параметры дня и рассчитывает историю прибыли YM.",
        schedule="Каждый час",
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.YANDEX_MARKET,),
        manual_run=True,
    )
    yandex_reputation: SyncJobMetadata = SyncJobMetadata(
        name="yandex_reputation_sync",
        title="Отзывы и рейтинг Яндекс Маркета",
        description="Обновляет рейтинг товаров и количество отзывов ЯМ.",
        schedule=None,
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.YANDEX_MARKET,),
        manual_run=True,
    )
    ozon_reputation: SyncJobMetadata = SyncJobMetadata(
        name="ozon_reputation_sync",
        title="Отзывы и рейтинг Ozon",
        description="Загружает оценки и отзывы товаров Ozon при наличии доступа к API отзывов.",
        schedule="Каждые сутки",
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.OZON,),
        manual_run=True,
    )
    ozon_procurement: SyncJobMetadata = SyncJobMetadata(
        name="ozon_procurement_export",
        title="Ozon для снабжения",
        description="Публикует в Google Таблицах цены и юнит-экономику Ozon за предыдущий московский день.",
        schedule=SCHEDULE_TEXTS.daily_msk_template.format(hour=OZON_PROCUREMENT.hour_msk),
        scope=JobScope.GLOBAL,
        marketplaces=(),
        manual_run=False,
    )
    ozon_orders: SyncJobMetadata = SyncJobMetadata(
        name="ozon_unit_economics_turnover_sync",
        title="ТО заказов Ozon",
        description="Каждые 30 минут загружает новые заказы и обновляет незавершённые отправления FBO/FBS; считает ТО и выкуп по дате заказа.",
        schedule="Каждые 30 мин.; при ошибке до 3 повторов через 1, 5 и 15 мин.",
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.OZON,),
        manual_run=True,
    )
    ozon_price_recovery: SyncJobMetadata = SyncJobMetadata(
        name="ozon_price_recovery",
        title="Проверка изменений цен Ozon",
        description="Сверяет незавершённые отправки и освобождает товары после истечения срока проверки.",
        schedule="При запуске и каждые 30 сек.",
        scope=JobScope.GLOBAL,
        marketplaces=(Marketplace.OZON,),
        manual_run=False,
    )
    ozon_prices: SyncJobMetadata = SyncJobMetadata(
        name="ozon_prices_sync",
        title="Цены Ozon",
        description="Каждый час загружает четыре цены Ozon; комиссию за продажу FBO сохраняет один раз за день по каждому товару.",
        schedule="Цены — каждый час; комиссия FBO — раз в день",
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.OZON,),
    )
    ozon_logistics: SyncJobMetadata = SyncJobMetadata(
        name="ozon_logistics_daily_sync",
        title="Логистика Ozon FBO за 30 дней",
        description="Рассчитывает доставку и возвраты по завершённым отправлениям FBO, упаковку и забор — по ожидаемым выкупам за 30 завершённых дней.",
        schedule="Ежедневно в 05:00 МСК; пропущенный запуск — после старта",
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.OZON,),
    )
    ozon_storage: SyncJobMetadata = SyncJobMetadata(
        name="ozon_storage_daily_sync",
        title="Хранение Ozon FBO за 30 дней",
        description="Рассчитывает стоимость хранения на ожидаемый выкуп по отчёту о размещении и заказам FBO за 30 завершённых дней.",
        schedule="По понедельникам в 06:00 МСК",
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.OZON,),
    )
    ozon_buyout: SyncJobMetadata = SyncJobMetadata(
        name="ozon_buyout_sync",
        title="Процент выкупа Ozon",
        description="Обновляет заказы FBO/FBS и выкуп по количествам за завершённые дни из настроек кабинета.",
        schedule="Каждые 4 часа",
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.OZON,),
    )
    ozon_margin: SyncJobMetadata = SyncJobMetadata(
        name="ozon_margin_daily_sync",
        title="Дневные параметры маржи Ozon",
        description="Сохраняет цены, расходы и процент выкупа текущего дня для расчёта прибыли за период.",
        schedule="Каждый час",
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.OZON,),
    )
    ozon_analytics_sources: SyncJobMetadata = SyncJobMetadata(
        name="ozon_analytics_sources_sync",
        title="Источники аналитики Ozon",
        description="Сохраняет цели, FBO в пути и дневную воронку по SKU с контрольными точками.",
        schedule=None,
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.OZON,),
    )
    ozon_chart_funnel: SyncJobMetadata = SyncJobMetadata(
        name="ozon_chart_funnel_daily",
        title="Динамика товаров Ozon",
        description="Загружает за вчера показы, корзины, конверсию и позицию в поиске и категории по SKU.",
        schedule="Ежедневно в 08:00 МСК",
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.OZON,),
    )
    ozon_ephemerides_stock: SyncJobMetadata = SyncJobMetadata(
        name="ozon_ephemerides_stock_snapshot",
        title="Недельный сток эфемерид Ozon",
        description="Неизменно фиксирует сохранённые остатки в понедельник; пропущенные недели не восстанавливает.",
        schedule=None,
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.OZON,),
    )
    ozon_prices_close: SyncJobMetadata = SyncJobMetadata(
        name="ozon_prices_daily_close",
        title="Дневная история цен Ozon",
        description="Фиксирует последние полученные цены и комиссии FBO за прошедшие дни по московскому времени.",
        schedule="Ежедневно в 00:00 МСК",
        scope=JobScope.GLOBAL,
        marketplaces=(Marketplace.OZON,),
    )
    ozon_advertising: SyncJobMetadata = SyncJobMetadata(
        name="ozon_unit_economics_advertising_sync",
        title="Реклама Ozon",
        description="Загружает расходы, показы и клики по товарам за 7 завершённых дней из Performance API.",
        schedule="Ежедневно в 04:00 МСК",
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.OZON,),
        manual_run=True,
    )
    ozon_advertising_breakdown: SyncJobMetadata = SyncJobMetadata(
        name="ozon_advertising_breakdown_sync",
        title="Реклама Ozon по дням и артикулам",
        description="Обновляет рекламу за сегодня. По артикулам сохраняет оплату за клики и оплату за заказ по всем товарам. При первом запуске загружает семь завершённых дней.",
        schedule="Каждые 30 мин.; вчерашний день закрывается после 04:30 МСК",
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.OZON,),
        manual_run=True,
    )
    yandex_advertising: SyncJobMetadata = SyncJobMetadata(
        name="yandex_advertising_sync",
        title="Реклама Яндекс Маркета",
        description="Обновляет затраты, показы и клики ЯМ по дням: сегодня и 6 предыдущих дней. История сохраняется.",
        schedule=None,
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.YANDEX_MARKET,),
        manual_run=True,
    )
    yandex_buyout: SyncJobMetadata = SyncJobMetadata(
        name="yandex_buyout_sync",
        title="Процент выкупа Яндекс Маркета",
        description="Доставки, отмены и возвраты из заказанных за период в настройках кабинета. Сегодня не включается.",
        schedule=None,
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.YANDEX_MARKET,),
        manual_run=True,
    )
    yandex_orders_previous_day_close: SyncJobMetadata = SyncJobMetadata(
        name="yandex_orders_previous_day_close_00_msk",
        title="Закрытие заказов Яндекс Маркета",
        description="Повторно загружает вчерашний день после его завершения.",
        schedule="Ежедневно в 00:00 МСК",
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.YANDEX_MARKET,),
        manual_run=True,
    )
    yandex_product_novelty: SyncJobMetadata = SyncJobMetadata(
        name="yandex_product_novelty_sync",
        title="Новизна товаров Яндекс Маркета",
        description="Проверяет заказы за неделю перед последними 21 днями. Обычные товары повторно не проверяет.",
        schedule=None,
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.YANDEX_MARKET,),
        manual_run=True,
    )
    yandex_storefront_prices: SyncJobMetadata = SyncJobMetadata(
        name="yandex_storefront_prices_sync",
        title="Цены витрины Яндекс Маркета",
        description="Цены покупателя без Пэй и почасовая история СПП актуального ассортимента.",
        schedule="Каждый час круглосуточно · МСК",
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.YANDEX_MARKET,),
        manual_run=True,
    )
    yandex_daily_prices: SyncJobMetadata = SyncJobMetadata(
        name="yandex_daily_prices_close_00_msk",
        title="Дневные цены витрины Яндекс Маркета",
        description="Закрывает завершённые дни истории цен и СПП, удаляет сохранённые почасовые записи.",
        schedule="Ежедневно в 00:05 · МСК",
        scope=JobScope.GLOBAL,
        marketplaces=(Marketplace.YANDEX_MARKET,),
        manual_run=True,
    )
    yandex_category_commissions: SyncJobMetadata = SyncJobMetadata(
        name="yandex_category_commissions_sync",
        title="Категории и комиссии Яндекс Маркета",
        description="Проверяет полную ветку категории каждого товара и комиссию размещения по магазинам FBY/FBS.",
        schedule="По понедельникам в 04:00 · МСК; пропущенная проверка — после запуска приложения",
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(Marketplace.YANDEX_MARKET,),
        manual_run=True,
    )
    wb_funnel_previous_day_close: SyncJobMetadata = SyncJobMetadata(
        name="wb_funnel_previous_day_close_00_msk",
        title="Закрытие воронки WB",
        description="Повторно загружает вчерашний день после его завершения.",
        schedule="Ежедневно в 00:00 МСК",
        scope=JobScope.STORES,
        marketplaces=(),
        manual_run=True,
    )
    wb_funnel_weekly_metrics: SyncJobMetadata = SyncJobMetadata(
        name="wb_funnel_weekly_metrics_sync",
        title="Процент выкупа WB",
        description="Обновляет процент выкупа по товарам за заданное в кабинете число завершённых дней.",
        schedule=None,
        scope=JobScope.STORES,
        marketplaces=(),
        manual_run=True,
    )
    unit_economics_1c_prices: SyncJobMetadata = SyncJobMetadata(
        name="unit_economics_1c_sync",
        title="Цены для юнит-экономики 1С",
        description="Обновляет цены WB, используемые в расчётах юнит-экономики.",
        schedule=None,
        scope=JobScope.STORES,
        marketplaces=(),
        manual_run=True,
    )
    unit_economics_1c_wallet: SyncJobMetadata = SyncJobMetadata(
        name="unit_economics_1c_wallet_sync",
        title="Цена WB Кошелька",
        description="Обновляет публичную цену товара с WB Кошельком.",
        schedule=None,
        scope=JobScope.STORES,
        marketplaces=(),
        manual_run=True,
    )
    unit_economics_1c_daily_margin: SyncJobMetadata = SyncJobMetadata(
        name="unit_economics_1c_daily_margin_snapshot_00_msk",
        title="Дневная маржа WB",
        description="Сохраняет наблюдения текущего дня, включая неполные параметры; история не восстанавливается текущими настройками.",
        schedule="Каждые 30 минут",
        scope=JobScope.STORES,
        marketplaces=(),
        manual_run=True,
    )
    unit_economics_1c_source: SyncJobMetadata = SyncJobMetadata(
        name="unit_economics_1c_source_sync",
        title="Данные 1С",
        description="Загружает закупку, фулфилмент и прочие данные 1С из листов WB и YM.",
        schedule=None,
        scope=JobScope.GLOBAL,
        marketplaces=(),
        manual_run=True,
    )
    ozon_unit_economics_1c_source: SyncJobMetadata = SyncJobMetadata(
        name="ozon_unit_economics_1c_source_sync",
        title="Данные 1С Ozon",
        description="Загружает себестоимость, затраты на ФФ, тег и комиссию компании из листов OZON.",
        schedule=None,
        scope=JobScope.GLOBAL,
        marketplaces=(),
        manual_run=True,
    )
    unit_economics_1c_reference: SyncJobMetadata = SyncJobMetadata(
        name="unit_economics_1c_reference_sync",
        title="Справочники юнит-экономики",
        description="Обновляет категории, комиссии и справочные данные WB.",
        schedule="Каждые сутки",
        scope=JobScope.GLOBAL,
        marketplaces=(),
        manual_run=True,
    )
    marketplace_stock_history: SyncJobMetadata = SyncJobMetadata(
        name="marketplace_stock_sync_and_history_23_msk",
        title="История остатков маркетплейсов",
        description="Сохраняет дневной снимок остатков на маркетплейсах.",
        schedule="Ежедневно в 23:59 МСК",
        scope=JobScope.STORE_MARKETPLACES,
        marketplaces=(
            Marketplace.WB,
            Marketplace.OZON,
            Marketplace.YANDEX_MARKET,
        ),
        manual_run=True,
    )
    fulfillment_stock_history: SyncJobMetadata = SyncJobMetadata(
        name="fulfillment_stock_history_00_msk",
        title="История остатков ФФ",
        description="Сохраняет дневной снимок остатков на фулфилментах.",
        schedule="Ежедневно в 00:00 МСК",
        scope=JobScope.GLOBAL,
        marketplaces=(),
        manual_run=True,
    )
    stock_sheet_export: SyncJobMetadata = SyncJobMetadata(
        name="stock_sheet_export",
        title="Google Таблицы",
        description="Выгружает остатки и FBS-заказы всех семи проектов в отдельные файлы по площадкам.",
        schedule="Проверка каждую минуту; общее расписание на вкладке Google",
        scope=JobScope.GLOBAL,
        marketplaces=(),
        manual_run=True,
    )
    ftp_wb_export: SyncJobMetadata = SyncJobMetadata(
        name="ftp_wb_export",
        title="FTP — себестоимость WB",
        description="Собирает себестоимость из пяти WB-листов и отправляет файл data.json на FTP.",
        schedule=None,
        scope=JobScope.GLOBAL,
        marketplaces=(),
        manual_run=True,
    )
    ftp_ozon_export: SyncJobMetadata = SyncJobMetadata(
        name="ftp_ozon_export",
        title="FTP — себестоимость Ozon",
        description="Собирает себестоимость из пяти Ozon-листов и отправляет data_ozon.json на FTP.",
        schedule=None,
        scope=JobScope.GLOBAL,
        marketplaces=(),
        manual_run=True,
    )
    wb_token_check: SyncJobMetadata = SyncJobMetadata(
        name="wb_token_check",
        title="Срок действия ключей WB",
        description="Проверяет дату окончания API-ключей Wildberries.",
        schedule=None,
        scope=JobScope.STORES,
        marketplaces=(),
        manual_run=True,
    )

    def ozon_advertising_metadata(self, *, articles_today_only: bool) -> SyncJobMetadata:
        if articles_today_only:
            return replace(
                self.ozon_advertising_breakdown,
                description="Сохраняет расходы по артикулам за текущий московский день: оплата за клики и оплата за заказ по всем товарам.",
                schedule="Каждые 30 минут за сегодня (МСК)",
            )
        return self.ozon_advertising_breakdown


JOBS: Final = JobCatalog()


class WeekAction(StrEnum):
    NUMBER = "number"
    SALES = "sales"
    STOCK = "stock"
    SEARCH = "search"
    FREEZE = "freeze"


class WeekIssue(StrEnum):
    EXPORT = "export"
    SOURCE_INCOMPLETE = "source_incomplete"
    SOURCE_MISSING = "source_missing"
    SOURCE_STALE = "source_stale"
    INVALID_SETTINGS = "invalid_settings"
    NOT_SAVED = "not_saved"
    BUSY = "busy"
    CREDENTIALS = "credentials"
    GOOGLE = "google"
    SOURCE = "source"
    SHEET_MISSING = "sheet_missing"
    WEEK_MISSING = "week_missing"
    HEADERS = "headers"
    AMBIGUOUS = "ambiguous"
    PRODUCT = "product"
    PROJECT = "project"
    DUPLICATE = "duplicate"
    MISSING_DATA = "missing_data"
    FUTURE = "future"
    TARGET = "target"
    MERGED = "merged"
    PROTECTED = "protected"
    ARRAY = "array"
    FORMULA = "formula"
    CHANGED = "changed"
    TOO_LARGE = "too_large"
    SELECTION = "selection"
    INTERRUPTED = "interrupted"
    INTERNAL = "internal"
    LEGACY = "legacy"


@dataclass(frozen=True, slots=True, kw_only=True)
class GoogleWeekConstants:
    export_period_days: int = 30
    export_batch_rows: int = 100
    export_clear_columns: int = 26
    sheet_epoch: str = "1899-12-30"
    fbs_export_statuses: frozenset[str] = frozenset({"awaiting_packaging", "awaiting_deliver", "delivering"})
    image_batch_size: int = 50
    poll_seconds: int = 30
    schedule_window_seconds: int = 60
    number_dependent_actions: frozenset[WeekAction] = frozenset(
        {WeekAction.SALES, WeekAction.STOCK, WeekAction.SEARCH}
    )
    startup_seconds: int = 10
    timeout_seconds: int = 30
    read_timeout_seconds: int = 60
    write_timeout_seconds: int = 180
    read_attempts: int = 3
    read_retry_seconds: float = 2
    retryable_statuses: frozenset[int] = frozenset({429, 500, 502, 503, 504})
    token_seconds: int = 3600
    max_payload_bytes: int = 1_800_000
    max_cells: int = 20
    max_sheet_name: int = 100
    diagnostic_sample_size: int = 3
    max_url_length: int = 2048
    freeze_anchor_column: int = 8
    days_per_week: int = 7
    funnel_raw_version: int = 3
    funnel_complete_version: int = 4
    ozon_cancelled_status: str = "cancelled"
    api_url: str = "https://sheets.googleapis.com/v4/spreadsheets"
    token_url: str = "https://oauth2.googleapis.com/token"
    scope: str = "https://www.googleapis.com/auth/spreadsheets"
    grant_type: str = "urn:ietf:params:oauth:grant-type:jwt-bearer"
    default_cells: tuple[str, ...] = ("F4",)
    default_weekday: int = 0
    default_time: str = "00:05"
    default_sheet: str = "2. Факт продаж"
    default_stock_sheets: tuple[str, ...] = (
        "Сток на складах ВБ",
        "Сток на складах Ozon",
        "Сток на складах ЯМ",
    )
    default_freeze_sheets: tuple[str, ...] = (
        "5. Базовый потенциал",
        "3. Реальный Сток общий - ШТ",
        "3.1. Адаптированный Сток общий - ШТ",
        "6. Исходный прогноз продаж - ШТ",
        "6.1 Адаптированный прогноз продаж - ШТ",
        "6г. Прогноз продаж - Объем товара",
        "3б. Сток общий - ЗЦ",
        "7а. В пути из Китая - ЗЦ",
        "7б. В пути из Китая - Объем",
    )
    identity_headers: tuple[str, str] = ("ARTICLE", "Проект")
    freeze_headers: frozenset[str] = frozenset(("ARTICLE", "BARCODE"))
    matching_key: str = "article_project"
    backup_folder: str = "google-week-marketplaces"
    grid_fields: str = (
        "namedRanges(namedRangeId,range),sheets(properties(sheetId,title,sheetType,gridProperties),merges,"
        "protectedRanges(range,namedRangeId,warningOnly,requestingUserCanEdit,unprotectedRanges),"
        "data(startRow,startColumn,rowData(values(userEnteredValue,effectiveValue,formattedValue,"
        "pivotTable,dataSourceTable,dataSourceFormula))))"
    )


GOOGLE_WEEK: Final = GoogleWeekConstants()


@dataclass(frozen=True, slots=True, kw_only=True)
class StockTestTarget:
    marketplace: Marketplace
    sheet_id: int
    sheet_name: str


@dataclass(frozen=True, slots=True, kw_only=True)
class GoogleStockTestConstants:
    spreadsheet_id: str = "1JpcVcDoS3AQSYwS6U7JnVTEKfEJkQ6Ox-ddDlWJI284"
    default_weekday: int = 4
    default_time: str = "15:00"
    server_run_time: str = "16:00"
    targets: tuple[StockTestTarget, ...] = (
        StockTestTarget(marketplace=Marketplace.WB, sheet_id=0, sheet_name="WB сток"),
        StockTestTarget(marketplace=Marketplace.OZON, sheet_id=1680588012, sheet_name="OZON сток"),
        StockTestTarget(marketplace=Marketplace.YANDEX_MARKET, sheet_id=792005970, sheet_name="ЯМ сток"),
    )
    order_targets: tuple[StockTestTarget, ...] = (
        StockTestTarget(marketplace=Marketplace.WB, sheet_id=1849798389, sheet_name="WB заказы"),
        StockTestTarget(marketplace=Marketplace.OZON, sheet_id=481027231, sheet_name="OZON заказы"),
        StockTestTarget(marketplace=Marketplace.YANDEX_MARKET, sheet_id=428806385, sheet_name="ЯМ заказы"),
    )
    orders_header: str = "ЗАКАЗЫ − ОТМЕНЫ"
    returns_header: str = "ОТ КЛИЕНТА"
    period_label: str = "Период заказов (МСК)"

    @property
    def spreadsheet_url(self) -> str:
        return f"https://docs.google.com/spreadsheets/d/{self.spreadsheet_id}/edit"


GOOGLE_STOCK_TEST: Final = GoogleStockTestConstants()


class CredentialMarketplace(StrEnum):
    WB = "wb"
    OZON = "ozon"
    YANDEX = "yandex"


@dataclass(frozen=True, slots=True, kw_only=True)
class UiAuthConstants:
    prefix: str = "/api/auth"
    login_path: str = "/api/auth/login"
    session_path: str = "/api/auth/session"
    logout_path: str = "/api/auth/logout"


UI_AUTH: Final = UiAuthConstants()


@dataclass(frozen=True, slots=True, kw_only=True)
class UiEconomicsConstants:
    proxy_prefix: str = "/static/checkstock-ui"
    ozon_path: str = "/api/unit-economics-1c/ozon"
    context_path: str = "/api/ui/context"
    comments_path: str = "/api/unit-economics-1c/product-comments/OZON"
    yandex_comments_path: str = f"/api/unit-economics-1c/product-comments/{Marketplace.YANDEX_MARKET}"
    legacy_view_param: str = "ui"
    legacy_view_value: str = "legacy"
    ozon_read_suffixes: frozenset[str] = frozenset(
        (
            "",
            "/catalog",
            "/category",
            "/history",
            "/logistics/tariffs",
            "/metrics",
            "/prices",
            "/prices/limits",
            "/products",
            "/promotions",
            "/promotions/entry",
            "/related",
            "/reports/target-price",
            "/table-events",
            "/table-version",
            "/tariffs",
        )
    )
    ozon_post_suffixes: frozenset[str] = frozenset(
        (
            "/calculator/calculate",
            "/calculator/target",
            "/logistics/calculate",
            "/prices/calculate",
            "/prices/preview",
            "/promotions/calculate",
            "/promotions/entry/preview",
        )
    )
    ozon_operation_roots: frozenset[str] = frozenset(("/prices", "/promotions/entry"))
    ozon_operation_actions: frozenset[str] = frozenset(("check", "confirm"))


UI_ECONOMICS: Final = UiEconomicsConstants()


@dataclass(frozen=True, slots=True, kw_only=True)
class UiCorsConstants:
    request_headers: frozenset[str] = frozenset(("accept", "content-type", "x-ozon-report-version"))
    report_headers: str = "X-Ozon-Report-Version, X-Ozon-Report-Published-At"


UI_CORS: Final = UiCorsConstants()


@dataclass(frozen=True, slots=True, kw_only=True)
class YandexEconomicsApiPaths:
    catalog: str = "/api/v2/sales/unit-economics-1c/yandex-market"

    @property
    def stock(self) -> str:
        return f"{self.catalog}/stock"

    @property
    def calculations(self) -> str:
        return f"{self.catalog}/calculations"

    def contains(self, path: str) -> bool:
        return path in (self.catalog, self.stock, self.calculations)


YANDEX_ECONOMICS_API: Final = YandexEconomicsApiPaths()


@dataclass(frozen=True, slots=True, kw_only=True)
class MarketplaceReadPaths:
    prefix: str = "/api/v2/marketplaces"

    @property
    def yandex_products(self) -> str:
        return f"{self.prefix}/yandex-market/products"

    @property
    def yandex_turnover(self) -> str:
        return f"{self.prefix}/yandex-market/turnover"

    @property
    def ozon_products(self) -> str:
        return f"{self.prefix}/ozon/products"

    @property
    def ozon_turnover(self) -> str:
        return f"{self.prefix}/ozon/turnover"

    @property
    def wb_products(self) -> str:
        return f"{self.prefix}/wb/products"

    @property
    def wb_turnover(self) -> str:
        return f"{self.prefix}/wb/turnover"

    def contains(self, path: str) -> bool:
        return path in (
            self.yandex_products,
            self.yandex_turnover,
            self.ozon_products,
            self.ozon_turnover,
            self.wb_products,
            self.wb_turnover,
        )


MARKETPLACE_READ_API: Final = MarketplaceReadPaths()


class UiAuthError(StrEnum):
    AUTH_REQUIRED = "auth_required"
    INVALID_CREDENTIALS = "invalid_credentials"
    INVALID_LOGIN_INPUT = "invalid_login_input"
    INVALID_ORIGIN = "invalid_origin"
    NOT_FOUND = "not_found"


class WebErrorCode(StrEnum):
    OZON_PRICE_CHANGE_IN_PROGRESS = "ozon_price_change_in_progress"
    SETTINGS_CONFLICT = "settings_conflict"
    FORBIDDEN = "forbidden"
    NOT_FOUND = "not_found"
    FEATURE_TOGGLE_STORAGE_ERROR = "feature_toggle_storage_error"
    INVALID_CREDENTIAL = "invalid_credential"
    CREDENTIAL_STORAGE = "credential_storage"
    CLIENT_ID_REQUIRED = "client_id_required"
    INVALID_TARGET = "invalid_target"
    NO_TARGETS = "no_targets"
    JOB_BUSY = "job_busy"
    JOB_FAILED = "job_failed"
    INTERRUPTED = "interrupted"
    COOLDOWN = "cooldown"
    INVALID_PERIOD = "invalid_period"
    INVALID_EXPORT_SETTINGS = "invalid_export_settings"
    INVALID_ARTICLE = "invalid_article"
    INVALID_PRICE_CALCULATION = "invalid_price_calculation"
    INVALID_CALCULATOR_SCENARIO = "invalid_calculator_scenario"
    OZON_CATEGORY_UNAVAILABLE = "ozon_category_unavailable"
    OZON_PRODUCT_NO_STOCK = "ozon_product_no_stock"
    OZON_RELATED_UNAVAILABLE = "ozon_related_unavailable"
    OZON_PROMOTIONS_UNAVAILABLE = "ozon_promotions_unavailable"
    OZON_PROMOTIONS_ACCESS_DENIED = "ozon_promotions_access_denied"
    OZON_PROMOTIONS_CREDENTIALS_MISSING = "ozon_promotions_credentials_missing"
    OZON_REVIEW_SUBSCRIPTION_REQUIRED = "ozon_review_subscription_required"


class UiAlertCode(StrEnum):
    SYNC_ERROR = "sync_error"
    ACCESS_DENIED = "access_denied"
    CREDENTIALS_MISSING = "credentials_missing"
    TOKEN_EXPIRING = "token_expiring"


class UiAlertScope(StrEnum):
    CREDENTIALS = "credentials"
    ADVERTISING = "advertising"
    REPUTATION = "reputation"


class StockScheme(StrEnum):
    FBS = "fbs"
    RFBS = "rfbs"
    FBO = "fbo"


class StockOperationFilter(StrEnum):
    DELIVERY = "delivery"
    TRANSFER = "transfer"
    FBS_TRANSFER = "fbs_transfer"
    SHIPMENT = "shipment"
    MANUAL_ADD = "manual_add"


@dataclass(frozen=True, slots=True, kw_only=True)
class StockReadConstants:
    wb_schemes: tuple[StockScheme, ...] = (StockScheme.FBS, StockScheme.FBO)
    ozon_schemes: tuple[StockScheme, ...] = (StockScheme.FBS, StockScheme.RFBS, StockScheme.FBO)
    yandex_schemes: tuple[StockScheme, ...] = (StockScheme.FBO, StockScheme.FBS)
    transfer_kinds: tuple[str, ...] = (
        "transfer",
        "transfer_dispatch",
        "transfer_receive",
        "transfer_receive_revert",
        "transfer_cancel",
    )
    shipment_kinds: tuple[str, ...] = (
        "shipment",
        "fbo_dispatch",
        "fbo_receive",
        "fbo_receive_revert",
        "fbo_cancel",
    )


STOCK_READ: Final = StockReadConstants()


class OzonDataIssueCode(StrEnum):
    STOCK_MISSING = "stock_missing"
    STOCK_PARTIAL = "stock_partial"
    SOURCE_ERROR = "source_error"
    REPUTATION_MISSING = "reputation_missing"
    SOURCE_MISSING = "source_missing"
    SOURCE_FIELD_MISSING = "source_field_missing"
    INBOUND_MISSING = "inbound_missing"
    TURNOVER_UNAVAILABLE = "turnover_unavailable"
    ORDERS_UNAVAILABLE = "orders_unavailable"
    ADVERTISING_UNAVAILABLE = "advertising_unavailable"


class InboundAvailability(StrEnum):
    AWAITING_ACCEPTANCE = "awaiting_acceptance"
    UNAVAILABLE = "unavailable"


class GoogleExportKind(StrEnum):
    STOCKS = "stocks"
    FBS_ORDERS = "fbs_orders"
    FBO_TRANSIT = "fbo_transit"


class ScheduleKind(StrEnum):
    INTERVAL = "interval"
    DAILY = "daily"
    WEEKLY = "weekly"
    WINDOW = "window"
    EXTERNAL = "external"


@dataclass(frozen=True, slots=True, kw_only=True)
class GoogleMarketplaceDefaults:
    marketplace: Marketplace
    spreadsheet_url: str
    stock_sheet_name: str
    export_orders_sheet_name: str
    export_fbo_sheet_name: str
    freeze_sheet_ids: tuple[int, ...]
    run_time: str
    weekday: int = 0
    sheet_name: str = "2. Факт продаж"
    sales_sheet_name: str = "2. Факт продаж"
    cells: tuple[str, ...] = ("B2",)
    schedule_kind: Literal[ScheduleKind.DAILY, ScheduleKind.WEEKLY] = ScheduleKind.DAILY
    schedule_managed: bool = True
    enabled_actions: frozenset[WeekAction] = frozenset(
        {WeekAction.NUMBER, WeekAction.SALES, WeekAction.STOCK, WeekAction.FREEZE}
    )
    export_actions: frozenset[GoogleExportKind] = frozenset(GoogleExportKind)
    export_stock_sheet_name: str = "Товары на ФФ + FBS"
    export_orders_quantity_column: str = "K"
    export_fbo_to_customer_column: str = "J"
    export_fbo_from_customer_column: str = "I"
    selection_initialized: bool = True


GOOGLE_MARKETPLACE_DEFAULTS: Final[tuple[GoogleMarketplaceDefaults, ...]] = (
    GoogleMarketplaceDefaults(
        marketplace=Marketplace.WB,
        spreadsheet_url="https://docs.google.com/spreadsheets/d/1h7JaZ4-AYnJ9K0ctddA4G43aNUdLTjpr_U6ZDufaabI/edit",
        stock_sheet_name="Сток на складах МП",
        export_orders_sheet_name="Сток на складах МП",
        export_fbo_sheet_name="Сток на складах МП",
        freeze_sheet_ids=(593127650,),
        run_time="06:00",
        weekday=4,
    ),
    GoogleMarketplaceDefaults(
        marketplace=Marketplace.OZON,
        spreadsheet_url="https://docs.google.com/spreadsheets/d/1_yyIJwl2COPbEUATOMGfABig6zoyWXyy27KlW3mC_ao/edit",
        stock_sheet_name="Сток на складах МП",
        export_orders_sheet_name="Сток на складах МП",
        export_fbo_sheet_name="Сток на складах МП",
        freeze_sheet_ids=(593127650,),
        run_time="06:05",
    ),
    GoogleMarketplaceDefaults(
        marketplace=Marketplace.YANDEX_MARKET,
        spreadsheet_url="https://docs.google.com/spreadsheets/d/18GNDg4Y9Ocnc4olfz9VIGMpEm_du6xxZAB9Tp1XRYd8/edit",
        stock_sheet_name="Сток на складах ЯМ",
        export_orders_sheet_name="Сток на складах ЯМ",
        export_fbo_sheet_name="Сток на складах ЯМ",
        freeze_sheet_ids=(1090366001,),
        run_time="06:10",
    ),
)


@dataclass(frozen=True, slots=True, kw_only=True)
class WebConstants:
    ozon_products_gzip_level: int = 6
    json_gzip_workers: int = 2
    api_key_max_length: int = 16_384
    client_id_max_length: int = 1_024
    client_id_suffix_length: int = 4
    target_max_length: int = 100
    product_comment_max_length: int = 480
    product_comment_article_max_length: int = 500
    product_comment_import_limit: int = 100
    history_retention_days: int = 30
    history_default_limit: int = 50
    history_max_limit: int = 200
    timezone: str = "Europe/Moscow"
    interrupted_status: str = "interrupted"
    week_days: int = 7
    report_max_days: int = 366
    inbound_stale_multiplier: int = 2
    inbound_stale_min_seconds: int = 3_600


WEB: Final = WebConstants()


@dataclass(frozen=True, slots=True, kw_only=True)
class YandexEconomicsConfig:
    refresh_lock: str = "yandex-economics-observations"
    day_input_bases: frozenset[str] = frozenset({"today_prices", "today_observations"})
    day_sources_index: str = "idx_yandex_economics_sources_store_source"
    daily_index: str = "idx_yandex_economics_daily_store_day"


YANDEX_ECONOMICS: Final = YandexEconomicsConfig()


@dataclass(frozen=True, slots=True, kw_only=True)
class YandexAnalyticsConstants:
    marketplace: str = "YANDEX MARKET"
    text_limit: int = 4_000
    version_limit: int = 2_147_483_646
    hours: int = 24
    week_days: int = 7
    traffic_days: int = 4
    max_days: int = 366
    history_weeks: int = 12
    decision_weeks: int = 6
    funnel_recent_days: int = 8
    first_week: date = date(2000, 1, 3)
    first_day: date = date(2000, 1, 1)
    diagnostic_value_limit: int = 120
    shipment_statuses: frozenset[str] = frozenset(
        {
            "CREATED",
            "RECEIVED",
            "IN_TRANSIT",
            "READY_FOR_PICKUP",
            "PICKED",
            "LOST",
            "EXPIRED",
            "CANCELLED",
            "FULFILMENT_RECEIVED",
            "PREPARED_FOR_UTILIZATION",
            "NOT_IN_DEMAND",
            "UTILIZED",
            "READY_FOR_EXPROPRIATION",
            "RECEIVED_FOR_EXPROPRIATION",
        }
    )
    return_instance_statuses: frozenset[str] = frozenset(
        {
            "CREATED",
            "RECEIVED",
            "IN_TRANSIT",
            "READY_FOR_PICKUP",
            "PICKED",
            "RECEIVED_ON_FULFILLMENT",
            "CANCELLED",
            "LOST",
            "UTILIZED",
            "PREPARED_FOR_UTILIZATION",
            "EXPROPRIATED",
            "NOT_IN_DEMAND",
        }
    )
    moving_statuses: frozenset[str] = frozenset({"RECEIVED", "IN_TRANSIT"})


YANDEX_ANALYTICS: Final = YandexAnalyticsConstants()


class OzonHistoryField(StrEnum):
    FUNNEL = "funnel"
    AD_CTR = "ad_ctr"
    ORDERS = "orders"
    STOCK = "stock"
    MARGIN = "margin"
    ADS = "ads"
    DRR = "drr"
    PRICE = "price"
    COINVEST = "coinvest"


class WarehouseGroup(StrEnum):
    FBO = "fbo"
    FBS = "fbs"
    FULFILLMENT = "ff"


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonWarehouseConstants:
    migration_batch_size: int = 500
    seller_schemes: tuple[str, ...] = ("fbs", "rfbs")
    stocks_scope: str = "stocks"
    catalog_scope: str = "catalog"


OZON_WAREHOUSES: Final = OzonWarehouseConstants()


class OzonHistoryPeriod(IntEnum):
    WEEK = 7
    FORTNIGHT = 14
    MONTH = 30


@dataclass(frozen=True, slots=True, kw_only=True)
class OzonHistoryConstants:
    visible_days: OzonHistoryPeriod = OzonHistoryPeriod.FORTNIGHT
    comparison_days: int = 7


OZON_HISTORY: Final = OzonHistoryConstants()


@dataclass(frozen=True, slots=True, kw_only=True)
class JobScheduleRule:
    name: str
    kind: ScheduleKind = ScheduleKind.INTERVAL
    seconds: int | None = None
    interval_setting: str | None = None
    hours: tuple[int, ...] = ()
    hour_setting: str | None = None
    minute: int = 0
    weekdays: tuple[int, ...] = ()
    weekly_hours: tuple[tuple[int, int], ...] = ()
    yandex_source: YandexSyncSource | None = None


JOB_SCHEDULE_RULES: Final = (
    JobScheduleRule(
        name=JOBS.yandex_analytics_funnel.name, interval_setting="yandex_analytics_funnel_interval_seconds"
    ),
    JobScheduleRule(
        name=JOBS.yandex_customer_transit.name, interval_setting="yandex_analytics_transit_interval_seconds"
    ),
    JobScheduleRule(
        name=JOBS.yandex_ephemerides_stock.name,
        kind=ScheduleKind.WEEKLY,
        hours=(EPHEMERIDES_STOCK_SCHEDULE.hour,),
        minute=EPHEMERIDES_STOCK_SCHEDULE.minute,
        weekdays=(EPHEMERIDES_STOCK_SCHEDULE.weekday,),
    ),
    JobScheduleRule(
        name=JOBS.database_backup.name, kind=ScheduleKind.DAILY, hours=(DATABASE_BACKUP.hour_msk,)
    ),
    JobScheduleRule(
        name=JOBS.session_cleanup.name, kind=ScheduleKind.DAILY, hours=(SCHEDULER.session_cleanup_hour_msk,)
    ),
    JobScheduleRule(name=JOBS.wb_standard_costs.name),
    *(JobScheduleRule(name=job.name, kind=ScheduleKind.EXTERNAL) for job in JOBS.google_weeks),
    JobScheduleRule(name=JOBS.ozon_advertising.name, kind=ScheduleKind.DAILY, hours=(4,)),
    JobScheduleRule(name=JOBS.wb_hourly_prices.name, interval_setting="wb_hourly_prices_interval_seconds"),
    JobScheduleRule(name=JOBS.yandex_daily_prices.name, kind=ScheduleKind.DAILY, hours=(0,), minute=5),
    JobScheduleRule(name=JOBS.wb_daily_prices.name, kind=ScheduleKind.DAILY, hours=(0,), minute=5),
    JobScheduleRule(name=JOBS.wb_customer_transit.name, seconds=14_400),
    JobScheduleRule(
        name=JOBS.wb_ephemerides_stock.name,
        kind=ScheduleKind.WEEKLY,
        hours=(EPHEMERIDES_STOCK_SCHEDULE.hour,),
        minute=EPHEMERIDES_STOCK_SCHEDULE.minute,
        weekdays=(EPHEMERIDES_STOCK_SCHEDULE.weekday,),
    ),
    JobScheduleRule(name=JOBS.catalog.name, kind=ScheduleKind.DAILY, hour_setting="catalog_sync_hour"),
    JobScheduleRule(name=JOBS.stock.name, interval_setting="auto_sync_interval_seconds"),
    JobScheduleRule(
        name=JOBS.inbound_supplies.name,
        interval_setting="inbound_sync_interval_seconds",
    ),
    JobScheduleRule(name=JOBS.supply_arrivals.name, interval_setting="supply_arrivals_sync_interval_seconds"),
    JobScheduleRule(name=JOBS.wb_advertising.name, interval_setting="wb_advertising_sync_interval_seconds"),
    JobScheduleRule(
        name=JOBS.wb_funnel_orders.name, interval_setting="wb_funnel_orders_sync_interval_seconds"
    ),
    JobScheduleRule(name=JOBS.yandex_orders.name, yandex_source=YandexSyncSource.ORDERS),
    JobScheduleRule(name=JOBS.yandex_economics.name, seconds=3_600),
    JobScheduleRule(name=JOBS.yandex_reputation.name, yandex_source=YandexSyncSource.REPUTATION),
    JobScheduleRule(
        name=JOBS.ozon_procurement.name, kind=ScheduleKind.DAILY, hours=(OZON_PROCUREMENT.hour_msk,)
    ),
    JobScheduleRule(name=JOBS.ozon_orders.name, seconds=OZON_ORDERS.interval_seconds),
    JobScheduleRule(
        name=JOBS.ozon_price_recovery.name, interval_setting="ozon_price_recovery_interval_seconds"
    ),
    JobScheduleRule(name=JOBS.ozon_prices.name, seconds=OZON_PRICES.interval_seconds),
    JobScheduleRule(name=JOBS.ozon_buyout.name, seconds=OZON_CABINET.interval_seconds),
    JobScheduleRule(name=JOBS.ozon_margin.name, seconds=OZON_MARGIN.interval_seconds),
    JobScheduleRule(name=JOBS.ozon_analytics_sources.name, seconds=OZON_ANALYTICS.interval_seconds),
    JobScheduleRule(
        name=JOBS.ozon_chart_funnel.name, kind=ScheduleKind.DAILY, hours=(OZON_ANALYTICS.funnel_morning_hour,)
    ),
    JobScheduleRule(
        name=JOBS.ozon_ephemerides_stock.name,
        kind=ScheduleKind.WEEKLY,
        hours=(OZON_ANALYTICS.stock_hour,),
        minute=OZON_ANALYTICS.stock_minute,
        weekdays=(OZON_ANALYTICS.stock_weekday,),
    ),
    JobScheduleRule(
        name=JOBS.ozon_logistics.name, kind=ScheduleKind.DAILY, hours=(OZON_LOGISTICS.run_hour_msk,)
    ),
    JobScheduleRule(
        name=JOBS.ozon_storage.name,
        kind=ScheduleKind.DAILY,
        hours=(OZON_STORAGE.run_hour_msk,),
    ),
    JobScheduleRule(
        name=JOBS.ozon_prices_close.name, kind=ScheduleKind.DAILY, hours=(OZON_PRICES.close_hour_msk,)
    ),
    JobScheduleRule(
        name=JOBS.ozon_advertising_breakdown.name,
        seconds=OZON_ADVERTISING.interval_seconds,
    ),
    JobScheduleRule(name=JOBS.yandex_advertising.name, yandex_source=YandexSyncSource.ADVERTISING),
    JobScheduleRule(name=JOBS.yandex_buyout.name, yandex_source=YandexSyncSource.BUYOUT),
    JobScheduleRule(name=JOBS.yandex_orders_previous_day_close.name, kind=ScheduleKind.DAILY, hours=(0,)),
    JobScheduleRule(name=JOBS.yandex_product_novelty.name, seconds=86_400),
    JobScheduleRule(name=JOBS.yandex_storefront_prices.name, kind=ScheduleKind.DAILY, hours=tuple(range(24))),
    JobScheduleRule(
        name=JOBS.yandex_category_commissions.name, kind=ScheduleKind.WEEKLY, hours=(4,), weekdays=(0,)
    ),
    JobScheduleRule(name=JOBS.wb_funnel_previous_day_close.name, kind=ScheduleKind.DAILY, hours=(0,)),
    JobScheduleRule(
        name=JOBS.wb_funnel_weekly_metrics.name, seconds=SCHEDULER.wb_funnel_weekly_metrics_interval_seconds
    ),
    JobScheduleRule(
        name=JOBS.unit_economics_1c_prices.name,
        interval_setting="unit_economics_1c_price_sync_interval_seconds",
    ),
    JobScheduleRule(
        name=JOBS.unit_economics_1c_wallet.name,
        interval_setting="unit_economics_1c_wallet_sync_interval_seconds",
    ),
    JobScheduleRule(name=JOBS.unit_economics_1c_daily_margin.name, seconds=1_800),
    JobScheduleRule(
        name=JOBS.unit_economics_1c_source.name,
        kind=ScheduleKind.DAILY,
        hour_setting="unit_economics_1c_source_sync_hour",
    ),
    JobScheduleRule(
        name=JOBS.ozon_unit_economics_1c_source.name,
        kind=ScheduleKind.DAILY,
        hour_setting="unit_economics_1c_source_sync_hour",
    ),
    JobScheduleRule(name=JOBS.unit_economics_1c_reference.name, seconds=86_400),
    JobScheduleRule(
        name=JOBS.marketplace_stock_history.name, kind=ScheduleKind.DAILY, hours=(23,), minute=59
    ),
    JobScheduleRule(name=JOBS.fulfillment_stock_history.name, kind=ScheduleKind.DAILY, hours=(0,)),
    JobScheduleRule(name=JOBS.stock_sheet_export.name, kind=ScheduleKind.EXTERNAL, seconds=60),
    JobScheduleRule(name=JOBS.ftp_wb_export.name, kind=ScheduleKind.WINDOW),
    JobScheduleRule(name=JOBS.ftp_ozon_export.name, kind=ScheduleKind.WINDOW),
    JobScheduleRule(name=JOBS.wb_token_check.name, interval_setting="token_check_interval_seconds"),
)


class AgentOzonRecordType(StrEnum):
    COMMENT = "comment"
    NOTE = "note"


class AgentOzonDataStatus(StrEnum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    MISSING = "missing"


class AgentOzonAnalysisStatus(StrEnum):
    MATCH = "match"
    UNKNOWN = "unknown"


class OzonStockOrdersBasis(StrEnum):
    AFTER_CANCELLATIONS = "after_cancellations"


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentOzonConfig:
    marketplace: str = "OZON"
    analysis_sample_limit: int = 7
    discovery: frozenset[str] = frozenset({"stores", "capabilities", "article-stores", "data-status"})
    exclusive: frozenset[str] = frozenset(
        {
            "ozon-buyout",
            "ozon-logistics",
            "ozon-storage",
            "ozon-advertising-breakdown",
            "ozon-commissions",
            "ozon-profit-details",
            "ozon-analyzer",
            "ozon-ephemerides",
            "ozon-sales",
            "ozon-analytics-comments",
        }
    )
    supported: frozenset[str] = frozenset(
        {
            "stores",
            "capabilities",
            "article-stores",
            "data-status",
            "products",
            "product-details",
            "product-newness",
            "product-reputation",
            "product-tags",
            "current-economics",
            "profit-calculator",
            "advertising",
            "advertising-campaigns",
            "stocks",
            "stock-value",
            "stock-operations",
            "prices",
            "costs",
            "profit",
            "target-prices",
            "loss-products",
            "profit-summary",
            "product-analysis",
            "stock-history",
            "orders",
            "inbound-supplies",
            "supply-arrivals",
            "stock-cost-report",
            "economics-history",
            "ozon-buyout",
            "ozon-logistics",
            "ozon-storage",
            "ozon-advertising-breakdown",
            "ozon-commissions",
            "ozon-profit-details",
            "ozon-analyzer",
            "ozon-ephemerides",
            "ozon-sales",
            "ozon-analytics-comments",
        }
    )
    source_tables: tuple[tuple[str, bool], ...] = (
        ("ozon_prices_current", False),
        ("ozon_prices_daily", True),
        ("ozon_margin_daily", True),
        ("ozon_buyout_daily", True),
        ("ozon_logistics_daily", True),
        ("ozon_storage_daily", True),
        ("ozon_advertising_source_windows", False),
        ("ozon_fbo_commissions_daily", True),
    )


AGENT_OZON: Final = AgentOzonConfig()


class WbRatingStatus(StrEnum):
    PROBLEM = "problem"
    HEALTHY = "healthy"
    NO_DATA = "no_data"


class WbRatingReportKind(StrEnum):
    COMPARISON = "rating-comparison"
    HISTORY = "rating-history"


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentWbRatingConfig:
    maximum_rating: int = 5
    maximum_period_days: int = 90
    precision: int = 2
    scope: str = "wb_joined_products"
    label: str = "Рейтинг склейки WB"


AGENT_WB_RATING: Final = AgentWbRatingConfig()

AGENT_YANDEX_PRICE_HISTORY: Final = "yandex-price-history"
AGENT_ANALYZER_PRO: Final = "analyzer-pro"

YANDEX_PRICE_HISTORY_LOCK: Final = 2026111601
