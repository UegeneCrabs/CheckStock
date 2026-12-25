import json
import os
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.constants import OZON_PROCUREMENT, OZON_REPORTS

MIN_PBKDF2_ITERATIONS = 100_000
MAX_PBKDF2_ITERATIONS = 5_000_000
TRUE_VALUES = {"1", "true", "yes", "on"}
FALSE_VALUES = {"0", "false", "no", "off"}
LOCAL_LEGACY_ORIGIN = "http://localhost:8000"
PUBLIC_LEGACY_ORIGIN = "https://rocketbm.ru"
MCP_DEFAULT_REDIRECT_URIS = (
    "https://claude.ai/api/mcp/auth_callback https://chatgpt.com/connector_platform_oauth_redirect"
)
BASE_DIR = Path(__file__).resolve().parent.parent


def _browser_origin(value: str | None, variable: str) -> str | None:
    if value is None:
        return None
    origin = urlsplit(value)
    if (
        (origin.scheme != "https" and (origin.scheme, origin.hostname) != ("http", "localhost"))
        or not origin.hostname
        or origin.username is not None
        or origin.netloc != origin.netloc.lower()
        or value != f"{origin.scheme}://{origin.netloc}"
        or any(character.isspace() for character in value)
    ):
        raise ValueError(f"{variable} must be an HTTPS origin or an HTTP localhost origin without a path")
    if origin.port in (0, 80 if origin.scheme == "http" else 443) or origin.netloc.endswith(":"):
        raise ValueError(f"{variable} must use a canonical port")
    return value


def _load_local_env(path: Path) -> None:
    """Load local defaults without overriding variables provided by the process."""
    if not path.is_file():
        return
    for name, value in dotenv_values(path).items():
        if value is not None:
            os.environ.setdefault(name, value)


_load_local_env(BASE_DIR / ".env")


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in TRUE_VALUES:
        return True
    if normalized in FALSE_VALUES:
        return False
    raise ValueError(f"{name} must be a boolean")


def _env_int(name: str, default: int, *, minimum: int = 0, maximum: int | None = None) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        parsed = int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc
    if parsed < minimum:
        raise ValueError(f"{name} must be at least {minimum}")
    if maximum is not None and parsed > maximum:
        raise ValueError(f"{name} must be at most {maximum}")
    return parsed


def _env_choice(
    name: str,
    default: str,
    choices: set[str],
    *,
    aliases: dict[str, str] | None = None,
) -> str:
    value = os.getenv(name, default).strip().lower()
    normalized = (aliases or {}).get(value, value)
    if normalized not in choices:
        raise ValueError(f"{name} must be one of: {', '.join(sorted(choices))}")
    return normalized


class WbStandardCostsSettings(BaseModel):
    model_config = ConfigDict(frozen=True, validate_default=True)

    interval_seconds: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_WB_STANDARD_INTERVAL_SECONDS", 14400, minimum=1), ge=1
    )
    startup_delay_seconds: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_WB_STANDARD_STARTUP_DELAY_SECONDS", 60, minimum=0), ge=0
    )
    retry_first_seconds: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_WB_STANDARD_RETRY_FIRST_SECONDS", 300, minimum=1), ge=1
    )
    retry_second_seconds: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_WB_STANDARD_RETRY_SECOND_SECONDS", 900, minimum=1), ge=1
    )
    finance_page_size: int = Field(
        default_factory=lambda: _env_int(
            "CHECKSTOCK_WB_STANDARD_FINANCE_PAGE_SIZE", 100000, minimum=1, maximum=100000
        ),
        ge=1,
        le=100000,
    )
    finance_max_pages: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_WB_STANDARD_FINANCE_MAX_PAGES", 1000, minimum=1), ge=1
    )
    card_page_size: int = Field(
        default_factory=lambda: _env_int(
            "CHECKSTOCK_WB_STANDARD_CARD_PAGE_SIZE", 100, minimum=1, maximum=100
        ),
        ge=1,
        le=100,
    )
    card_max_pages: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_WB_STANDARD_CARD_MAX_PAGES", 10000, minimum=1), ge=1
    )
    storage_poll_attempts: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_WB_STANDARD_STORAGE_POLL_ATTEMPTS", 30, minimum=1), ge=1
    )
    storage_poll_seconds: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_WB_STANDARD_STORAGE_POLL_SECONDS", 5, minimum=0), ge=0
    )


class OzonApiLimitsSettings(BaseModel):
    model_config = ConfigDict(frozen=True, validate_default=True)

    seller_requests_per_second: float = Field(
        default_factory=lambda: float(os.getenv("CHECKSTOCK_OZON_SELLER_REQUESTS_PER_SECOND", "40")),
        gt=0,
        le=50,
        allow_inf_nan=False,
    )
    performance_organizations: dict[str, str] = Field(
        default_factory=lambda: json.loads(
            os.getenv("CHECKSTOCK_OZON_PERFORMANCE_ORGANIZATIONS", "").strip() or "{}"
        )
    )

    @model_validator(mode="after")
    def nonempty_organizations(self) -> "OzonApiLimitsSettings":
        if any(
            not store.strip() or not organization.strip()
            for store, organization in self.performance_organizations.items()
        ):
            raise ValueError("Performance organization mappings must be nonempty")
        return self


class DatabaseBackupSettings(BaseModel):
    model_config = ConfigDict(frozen=True, validate_default=True)

    enabled: bool = Field(default_factory=lambda: _env_bool("CHECKSTOCK_BACKUP_ENABLED", False))
    folder_id: str = Field(
        default_factory=lambda: os.getenv("CHECKSTOCK_BACKUP_DRIVE_FOLDER_ID", "").strip(),
        pattern=r"^[A-Za-z0-9_-]*$",
    )
    directory: Path = Field(
        default_factory=lambda: Path(
            os.getenv("CHECKSTOCK_BACKUP_DIRECTORY", BASE_DIR / "data" / "backups" / "database")
        )
    )
    pg_dump: str = Field(default_factory=lambda: os.getenv("CHECKSTOCK_BACKUP_PG_DUMP", "pg_dump"))
    pg_restore: str = Field(default_factory=lambda: os.getenv("CHECKSTOCK_BACKUP_PG_RESTORE", "pg_restore"))
    process_timeout_seconds: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_BACKUP_TIMEOUT_SECONDS", 7200, minimum=60), ge=60
    )
    http_timeout_seconds: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_BACKUP_HTTP_TIMEOUT_SECONDS", 180, minimum=10), ge=10
    )


class Settings(BaseModel):
    yandex_analytics_funnel_history_refresh_seconds: int = Field(
        default_factory=lambda: _env_int(
            "CHECKSTOCK_YANDEX_ANALYTICS_FUNNEL_HISTORY_REFRESH_SECONDS", 14400, minimum=1
        ),
        ge=1,
    )
    yandex_analytics_funnel_interval_seconds: int = Field(
        default_factory=lambda: _env_int(
            "CHECKSTOCK_YANDEX_ANALYTICS_FUNNEL_INTERVAL_SECONDS", 900, minimum=1
        ),
        ge=1,
    )
    yandex_analytics_transit_interval_seconds: int = Field(
        default_factory=lambda: _env_int(
            "CHECKSTOCK_YANDEX_ANALYTICS_TRANSIT_INTERVAL_SECONDS", 14400, minimum=1
        ),
        ge=1,
    )
    yandex_analytics_startup_delay_seconds: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_YANDEX_ANALYTICS_STARTUP_DELAY_SECONDS", 180, minimum=0),
        ge=0,
    )
    model_config = ConfigDict(extra="forbid", frozen=True, validate_default=True)

    wb_standard_costs: WbStandardCostsSettings = Field(default_factory=WbStandardCostsSettings)
    ozon_api_limits: OzonApiLimitsSettings = Field(default_factory=OzonApiLimitsSettings)
    database_backup: DatabaseBackupSettings = Field(default_factory=DatabaseBackupSettings)
    ozon_procurement_enabled: bool = Field(
        default_factory=lambda: _env_bool("CHECKSTOCK_OZON_PROCUREMENT_ENABLED", False)
    )
    ozon_procurement_document_id: str = Field(
        default_factory=lambda: os.getenv(
            "CHECKSTOCK_OZON_PROCUREMENT_DOCUMENT_ID", OZON_PROCUREMENT.document_id
        ).strip()
    )
    ozon_procurement_sheet_id: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_PROCUREMENT_SHEET_ID", OZON_PROCUREMENT.sheet_id)
    )
    google_stock_test_enabled: bool = Field(
        default_factory=lambda: _env_bool("CHECKSTOCK_GOOGLE_STOCK_TEST_ENABLED", False)
    )
    google_stock_test_seed_schedule: bool = Field(
        default_factory=lambda: _env_bool("CHECKSTOCK_GOOGLE_STOCK_TEST_SEED_SCHEDULE", False)
    )

    @property
    def export_error_log_directory(self) -> Path:
        parent = self.log_file.parent if self.log_file else self.database_path.parent
        return parent / "export-errors"

    base_dir: Path
    database_path: Path
    ozon_advertising_daily_path: Path | None = None
    ozon_products_cache_import_marker: Path | None = None
    ozon_advertising_articles_today_only: bool = False
    ozon_advertising_tokens_path: Path | None = None
    ozon_list_cache_enabled: bool = Field(
        default_factory=lambda: _env_bool("CHECKSTOCK_OZON_LIST_CACHE_ENABLED", True)
    )
    ozon_report_refresh_seconds: int = Field(
        default_factory=lambda: _env_int(
            "CHECKSTOCK_OZON_REPORT_REFRESH_SECONDS", OZON_REPORTS.report_refresh_seconds, minimum=1
        ),
        ge=1,
    )
    ozon_list_cache_seconds: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_LIST_CACHE_TTL_SECONDS", 120, minimum=0), ge=0
    )
    ozon_list_cache_entries: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_LIST_CACHE_MAX_ENTRIES", 128, minimum=0), ge=0
    )
    ozon_list_cache_bytes: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_LIST_CACHE_MAX_BYTES", 67108864, minimum=0), ge=0
    )
    ozon_list_cache_entry_bytes: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_LIST_CACHE_MAX_ENTRY_BYTES", 16777216, minimum=0),
        ge=0,
    )
    ozon_list_cache_slots: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_LIST_CACHE_BUILD_SLOTS", 1, minimum=1), ge=1
    )
    ozon_list_cache_queue: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_LIST_CACHE_QUEUE", 16, minimum=0), ge=0
    )
    ozon_addressed_slots: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_ADDRESSED_SLOTS", 1, minimum=0), ge=0
    )
    ozon_addressed_queue: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_ADDRESSED_QUEUE", 12, minimum=0), ge=0
    )
    ozon_report_yield_ms: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_REPORT_YIELD_MS", 8, minimum=0), ge=0
    )
    ozon_report_threaded_json: bool = Field(
        default_factory=lambda: _env_bool("CHECKSTOCK_OZON_REPORT_THREADED_JSON", False)
    )
    ozon_list_cache_waiters: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_LIST_CACHE_MAX_WAITERS", 96, minimum=1), ge=1
    )
    ozon_list_cache_timeout: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_LIST_CACHE_WAIT_SECONDS", 180, minimum=1), ge=1
    )
    ozon_target_cache_enabled: bool = Field(
        default_factory=lambda: _env_bool("CHECKSTOCK_OZON_TARGET_CACHE_ENABLED", True)
    )
    ozon_target_cache_seconds: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_TARGET_CACHE_TTL_SECONDS", 120, minimum=0), ge=0
    )
    ozon_target_cache_bytes: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_TARGET_CACHE_MAX_BYTES", 8388608, minimum=0), ge=0
    )
    ozon_target_entry_bytes: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_TARGET_CACHE_MAX_ENTRY_BYTES", 4194304, minimum=0),
        ge=0,
    )
    ozon_target_cache_entries: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_TARGET_CACHE_MAX_ENTRIES", 128, minimum=0), ge=0
    )
    ozon_full_cache_enabled: bool = Field(
        default_factory=lambda: _env_bool("CHECKSTOCK_OZON_FULL_CACHE_ENABLED", True)
    )
    ozon_full_cache_seconds: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_FULL_CACHE_TTL_SECONDS", 120, minimum=0), ge=0
    )
    ozon_detail_cache_seconds: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_FULL_CACHE_DETAIL_TTL_SECONDS", 120, minimum=0),
        ge=0,
    )
    ozon_dimensions_retry: int = Field(
        default_factory=lambda: _env_int(
            "CHECKSTOCK_OZON_FULL_CACHE_DIMENSIONS_RETRY_SECONDS", 10, minimum=0
        ),
        ge=0,
    )
    ozon_full_cache_bytes: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_FULL_CACHE_MAX_BYTES", 88 << 20, minimum=0), ge=0
    )
    ozon_full_entry_bytes: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_FULL_CACHE_MAX_ENTRY_BYTES", 41943040, minimum=0),
        ge=0,
    )
    ozon_detail_cache_bytes: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_FULL_CACHE_DETAIL_MAX_BYTES", 15728640, minimum=0),
        ge=0,
    )
    ozon_detail_entry_bytes: int = Field(
        default_factory=lambda: _env_int(
            "CHECKSTOCK_OZON_FULL_CACHE_DETAIL_MAX_ENTRY_BYTES", 2097152, minimum=0
        ),
        ge=0,
    )
    ozon_full_cache_entries: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_FULL_CACHE_MAX_ENTRIES", 8, minimum=0), ge=0
    )
    ozon_detail_cache_entries: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_FULL_CACHE_DETAIL_MAX_ENTRIES", 128, minimum=0),
        ge=0,
    )
    ozon_report_run_timeout: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_FULL_CACHE_BUILD_SECONDS", 120, minimum=1), ge=1
    )
    ozon_report_queue_timeout: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_FULL_CACHE_QUEUE_SECONDS", 120, minimum=1), ge=1
    )
    ozon_warehouse_cache_enabled: bool = Field(
        default_factory=lambda: _env_bool("CHECKSTOCK_OZON_WAREHOUSE_CACHE_ENABLED", True)
    )
    ozon_warehouse_cache_seconds: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_WAREHOUSE_CACHE_TTL_SECONDS", 60, minimum=0),
        ge=0,
    )
    ozon_warehouse_cache_bytes: int = Field(default=1 << 20, ge=0)
    ozon_warehouse_cache_entry_bytes: int = Field(default=64 << 10, ge=0)
    ozon_warehouse_cache_entries: int = Field(default=256, ge=0)
    ozon_warehouse_slots: int = Field(default=2, ge=1)
    ozon_warehouse_queue: int = Field(default=16, ge=0)
    ozon_warehouse_waiters: int = Field(default=64, ge=1)
    ozon_warehouse_timeout: int = Field(default=10, ge=1)
    ozon_inbound_cache_enabled: bool = Field(
        default_factory=lambda: _env_bool("CHECKSTOCK_OZON_INBOUND_CACHE_ENABLED", True)
    )
    ozon_inbound_cache_seconds: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_INBOUND_CACHE_TTL_SECONDS", 300, minimum=0), ge=0
    )
    ozon_inbound_cache_bytes: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_INBOUND_CACHE_MAX_BYTES", 56 << 20, minimum=0), ge=0
    )
    ozon_inbound_cache_entry_bytes: int = Field(default=16 << 20, ge=0)
    ozon_inbound_cache_entries: int = Field(default=16, ge=0)
    ozon_inbound_index_bytes: int = Field(default=1 << 20, ge=0)
    ozon_inbound_index_entry_bytes: int = Field(default=256 << 10, ge=0)
    ozon_inbound_cache_slots: int = Field(default=2, ge=1)
    ozon_inbound_cache_queue: int = Field(default=16, ge=0)
    ozon_inbound_cache_waiters: int = Field(default=64, ge=1)
    ozon_inbound_cache_timeout: int = Field(default=10, ge=1)
    ozon_history_cache_seconds: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_HISTORY_CACHE_SECONDS", 90, minimum=0), ge=0
    )
    ozon_unit_profit_cache_seconds: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_UNIT_PROFIT_CACHE_SECONDS", 60, minimum=0), ge=0
    )
    ozon_large_identity_limit: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_LARGE_IDENTITY_LIMIT_BYTES", 24 << 20, minimum=0),
        ge=0,
    )
    ozon_standard_max_age: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_STANDARD_REPORT_MAX_AGE_SECONDS", 3600, minimum=1),
        ge=1,
    )
    ozon_standard_refresh_retry: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_STANDARD_REPORT_RETRY_SECONDS", 60, minimum=1),
        ge=1,
    )
    ozon_products_cache_seconds: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_PRODUCTS_CACHE_SECONDS", 1800), ge=0
    )
    database_url: str | None = None
    async_postgres_pool_size: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_ASYNC_POSTGRES_POOL_SIZE", 5, minimum=1), ge=1
    )
    async_postgres_max_overflow: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_ASYNC_POSTGRES_MAX_OVERFLOW", 10, minimum=0), ge=0
    )
    async_postgres_pool_timeout: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_ASYNC_POSTGRES_POOL_TIMEOUT_SECONDS", 30, minimum=1),
        ge=1,
    )
    async_postgres_command_timeout: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_ASYNC_POSTGRES_COMMAND_TIMEOUT_SECONDS", 0, minimum=0),
        ge=0,
    )
    database_timeout_seconds: int = Field(ge=1)
    database_busy_timeout_ms: int = Field(ge=1)
    templates_dir: Path
    static_dir: Path
    admin_seed_path: Path
    agent_tokens_path: Path = BASE_DIR / "secrets" / "chatgpt_tokens.json"
    wb_tokens_path: Path
    ozon_tokens_path: Path
    ozon_tariffs_path: Path = BASE_DIR / "app" / "ozon" / "data" / "commission-tariffs.json"
    ozon_tariff_response_cache_enabled: bool = Field(
        default_factory=lambda: _env_bool("CHECKSTOCK_OZON_TARIFF_RESPONSE_CACHE_ENABLED", True)
    )
    ozon_category_cache_seconds: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_CATEGORY_CACHE_SECONDS", 3600, minimum=0), ge=0
    )
    ozon_related_cache_seconds: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_RELATED_CACHE_SECONDS", 3600, minimum=0), ge=0
    )
    ozon_promotions_cache_seconds: int = Field(default=300, ge=0)
    ozon_promotions_timeout_seconds: int = Field(default=60, ge=1)
    ozon_promotion_entry_preview_seconds: int = Field(default=180, ge=10)
    ozon_price_change_deadline_seconds: int = Field(default=900, ge=1)
    ozon_price_recovery_enabled: bool = Field(
        default_factory=lambda: _env_bool("CHECKSTOCK_OZON_PRICE_RECOVERY_ENABLED", True)
    )
    ozon_price_recovery_interval_seconds: int = Field(default=30, ge=1, le=30)
    ozon_price_recovery_read_seconds: int = Field(default=60, ge=60)
    ozon_price_recovery_batch_size: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_PRICE_RECOVERY_BATCH_SIZE", 100, minimum=1), ge=1
    )
    ozon_price_recovery_concurrency: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_PRICE_RECOVERY_CONCURRENCY", 4, minimum=1), ge=1
    )
    ozon_price_recovery_budget_seconds: int = Field(
        default_factory=lambda: _env_int(
            "CHECKSTOCK_OZON_PRICE_RECOVERY_BUDGET_SECONDS", 15, minimum=1, maximum=25
        ),
        ge=1,
        le=25,
    )
    ozon_price_recovery_timeout_seconds: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_OZON_PRICE_RECOVERY_TIMEOUT_SECONDS", 5, minimum=1), ge=1
    )
    ozon_price_change_preview_seconds: int = Field(default=180, ge=10)
    ozon_price_change_verify_attempts: int = Field(default=3, ge=1, le=10)
    ozon_minimum_verify_attempts: int = Field(
        default_factory=lambda: _env_int(
            "CHECKSTOCK_OZON_MINIMUM_VERIFY_ATTEMPTS", 60, minimum=1, maximum=300
        ),
        ge=1,
        le=300,
    )
    ozon_price_change_verify_interval_seconds: float = Field(default=2, ge=0, le=30)
    yandex_tokens_path: Path
    google_service_account_path: Path
    ozon_json_gzip: bool = Field(default_factory=lambda: _env_bool("CHECKSTOCK_OZON_JSON_GZIP", True))
    json_gzip_min_bytes: int = Field(default_factory=lambda: _env_int("CHECKSTOCK_JSON_GZIP_MIN_BYTES", 1024))
    json_gzip_level: int = Field(
        default_factory=lambda: _env_int("CHECKSTOCK_JSON_GZIP_LEVEL", 6, minimum=0, maximum=9)
    )
    profile_http: bool = Field(default_factory=lambda: _env_bool("CHECKSTOCK_PROFILE_HTTP", False))
    log_level: str
    log_file: Path | None = None
    slow_request_threshold_ms: int = Field(ge=1)
    background_sync_enabled: bool
    economics_preview_enabled: bool = False
    funnel_orders_sync_enabled: bool
    unit_economics_1c_price_sync_enabled: bool
    wb_hourly_prices_enabled: bool = True
    unit_economics_1c_source_sync_hour: int = Field(ge=0, le=23)
    ftp_export_enabled: bool
    ftp_export_start_hour: int = Field(ge=0, le=23)
    ftp_export_start_minute: int = Field(ge=0, le=59)
    ftp_export_deadline_hour: int = Field(ge=1, le=23)
    ftp_export_retry_interval_seconds: int = Field(ge=60)
    ftp_timeout_seconds: int = Field(ge=1)
    ftp_host_wb: str = ""
    ftp_user_wb: str = ""
    ftp_password_wb: str = ""
    ftp_host_ozon: str = ""
    ftp_user_ozon: str = ""
    ftp_password_ozon: str = ""
    ftp_tls: str = "auto"
    ftp_mode: str = "auto"
    ftp_prot: str = "auto"
    token_check_interval_seconds: int = Field(ge=1)
    unit_economics_1c_price_sync_startup_delay_seconds: int = Field(ge=0)
    wb_advertising_sync_startup_delay_seconds: int = Field(ge=0)
    auto_sync_interval_seconds: int = Field(ge=1)
    inbound_sync_interval_seconds: int = Field(default=1800, ge=300)
    supply_arrivals_spreadsheet_id: str = Field(
        default="16yqGq_tIuhtjgDG55QrF8asiAPIMFNq1zrqOdBEPBoc", pattern=r"^[A-Za-z0-9_-]+$"
    )
    supply_arrivals_sheet_gid: int = Field(default=582873931, ge=0)
    supply_arrivals_sync_interval_seconds: int = Field(default=900, ge=300)
    catalog_sync_hour: int = Field(ge=0, le=23)
    wb_advertising_sync_interval_seconds: int = Field(ge=1)
    wb_funnel_orders_sync_interval_seconds: int = Field(ge=1)
    unit_economics_1c_price_sync_interval_seconds: int = Field(ge=1)
    unit_economics_1c_wallet_sync_interval_seconds: int = Field(ge=1)
    wb_hourly_prices_interval_seconds: int = Field(default=3600, ge=1)
    wb_storefront_dest: str = Field(min_length=1)
    wb_storefront_batch_size: int = Field(ge=1, le=1_000)
    wb_storefront_auto_refresh: bool = True
    wb_storefront_browser_headless: bool = True
    wb_storefront_browser_no_sandbox: bool = False
    session_ttl_days: int = Field(ge=1)
    session_cookie_secure: bool
    ui_origin: str | None = None
    legacy_origin: str | None = None
    pbkdf2_iterations: int = Field(ge=MIN_PBKDF2_ITERATIONS, le=MAX_PBKDF2_ITERATIONS)
    warehouse_display_limit: int = Field(ge=1)
    operation_history_limit: int = Field(ge=1)
    ff_import_timeout_seconds: int = Field(ge=1)
    wb_request_timeout_seconds: int = Field(ge=1)
    ozon_request_timeout_seconds: int = Field(ge=1)
    ozon_logistics_request_interval_seconds: float = Field(default=2, ge=0, allow_inf_nan=False)
    ozon_logistics_request_attempts: int = Field(default=20, ge=1, le=20)
    ozon_storage_request_interval_seconds: float = Field(default=1, ge=0, allow_inf_nan=False)
    yandex_request_timeout_seconds: int = Field(ge=1)
    wb_request_attempts: int = Field(ge=1, le=20)
    ozon_request_attempts: int = Field(ge=1, le=20)
    yandex_request_attempts: int = Field(ge=1, le=20)
    wb_retry_backoff_seconds: int = Field(ge=0)
    ozon_retry_backoff_seconds: int = Field(ge=0)
    yandex_retry_backoff_seconds: int = Field(ge=0)
    wb_sales_max_pages: int = Field(ge=1)
    rnp_report_download_timeout_seconds: int = Field(ge=1)
    rnp_report_poll_attempts: int = Field(ge=1)
    rnp_report_poll_interval_seconds: int = Field(ge=0)

    @field_validator("ui_origin")
    @classmethod
    def validate_ui_origin(cls, value: str | None) -> str | None:
        return _browser_origin(value, "CHECKSTOCK_UI_ORIGIN")

    @field_validator("legacy_origin")
    @classmethod
    def validate_legacy_origin(cls, value: str | None) -> str | None:
        return _browser_origin(value, "CHECKSTOCK_LEGACY_ORIGIN")

    @property
    def browser_api_origin(self) -> str:
        if self.legacy_origin:
            return self.legacy_origin
        if self.ui_origin and self.ui_origin.startswith("http://localhost"):
            return LOCAL_LEGACY_ORIGIN
        return PUBLIC_LEGACY_ORIGIN

    @model_validator(mode="after")
    def validate_runtime_settings(self) -> "Settings":
        start_minutes = self.ftp_export_start_hour * 60 + self.ftp_export_start_minute
        if start_minutes >= self.ftp_export_deadline_hour * 60:
            raise ValueError("FTP export start must be earlier than its deadline")
        return self

    @classmethod
    def from_env(cls) -> "Settings":
        base_dir = BASE_DIR
        database_path = Path(os.getenv("CHECKSTOCK_DB_PATH", base_dir / "data" / "checkstock.db"))
        database_url = os.getenv("CHECKSTOCK_DATABASE_URL", "").strip() or None
        if database_url and not database_url.startswith(("postgresql://", "postgresql+psycopg://")):
            raise ValueError("CHECKSTOCK_DATABASE_URL must be a PostgreSQL URL")
        log_level = os.getenv("CHECKSTOCK_LOG_LEVEL", "INFO").upper()
        if log_level not in {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"}:
            raise ValueError("CHECKSTOCK_LOG_LEVEL must be a standard logging level")
        return cls(
            base_dir=base_dir,
            database_path=database_path,
            ozon_products_cache_import_marker=Path(marker)
            if (marker := os.getenv("CHECKSTOCK_OZON_PRODUCTS_CACHE_IMPORT_MARKER", "").strip())
            else None,
            ozon_advertising_articles_today_only=_env_bool(
                "CHECKSTOCK_OZON_ADVERTISING_ARTICLES_TODAY_ONLY", False
            ),
            ozon_advertising_tokens_path=base_dir / ad_keys
            if (ad_keys := os.getenv("CHECKSTOCK_OZON_ADVERTISING_TOKENS_PATH", "").strip())
            else None,
            ozon_advertising_daily_path=base_dir / sidecar
            if (sidecar := os.getenv("CHECKSTOCK_OZON_ADVERTISING_DAILY_PATH", "").strip())
            else database_path.parent / "ozon-advertising-daily.sqlite",
            database_url=database_url,
            database_timeout_seconds=_env_int("CHECKSTOCK_DB_TIMEOUT_SECONDS", 30, minimum=1),
            database_busy_timeout_ms=_env_int("CHECKSTOCK_DB_BUSY_TIMEOUT_MS", 30_000, minimum=1),
            templates_dir=Path(os.getenv("CHECKSTOCK_TEMPLATES_DIR", base_dir / "templates")),
            static_dir=Path(os.getenv("CHECKSTOCK_STATIC_DIR", base_dir / "static")),
            agent_tokens_path=Path(
                os.getenv("CHECKSTOCK_AGENT_TOKENS_PATH", base_dir / "secrets" / "chatgpt_tokens.json")
            ),
            admin_seed_path=Path(
                os.getenv("CHECKSTOCK_ADMIN_SEED_PATH", base_dir / "secrets" / "admin_seed.json")
            ),
            wb_tokens_path=Path(
                os.getenv("CHECKSTOCK_WB_TOKENS_PATH", base_dir / "secrets" / "wb_tokens.json")
            ),
            ozon_tokens_path=Path(
                os.getenv("CHECKSTOCK_OZON_TOKENS_PATH", base_dir / "secrets" / "ozon_tokens.json")
            ),
            yandex_tokens_path=Path(
                os.getenv("CHECKSTOCK_YANDEX_TOKENS_PATH", base_dir / "secrets" / "yandex_tokens.json")
            ),
            google_service_account_path=Path(
                os.getenv(
                    "CHECKSTOCK_GOOGLE_SERVICE_ACCOUNT_PATH",
                    base_dir / "secrets" / "google_service_account.json",
                )
            ),
            log_level=log_level,
            log_file=Path(log_file) if (log_file := os.getenv("CHECKSTOCK_LOG_FILE", "").strip()) else None,
            slow_request_threshold_ms=_env_int("CHECKSTOCK_SLOW_REQUEST_THRESHOLD_MS", 1_000, minimum=1),
            background_sync_enabled=not _env_bool("CHECKSTOCK_DISABLE_BACKGROUND_SYNC", False),
            economics_preview_enabled=(
                _env_bool("CHECKSTOCK_ECONOMICS_PREVIEW_ENABLED", False)
                if "CHECKSTOCK_ECONOMICS_PREVIEW_ENABLED" in os.environ
                else _env_int("CHECKSTOCK_ECONOMICS_PREVIEW_USER_ID", 0) > 0
            ),
            inbound_sync_interval_seconds=_env_int(
                "CHECKSTOCK_INBOUND_SYNC_INTERVAL_SECONDS", 1800, minimum=300
            ),
            supply_arrivals_spreadsheet_id=os.getenv(
                "CHECKSTOCK_SUPPLY_ARRIVALS_SPREADSHEET_ID", "16yqGq_tIuhtjgDG55QrF8asiAPIMFNq1zrqOdBEPBoc"
            ),
            supply_arrivals_sheet_gid=_env_int("CHECKSTOCK_SUPPLY_ARRIVALS_SHEET_GID", 582873931),
            supply_arrivals_sync_interval_seconds=_env_int(
                "CHECKSTOCK_SUPPLY_ARRIVALS_SYNC_INTERVAL_SECONDS", 900, minimum=300
            ),
            funnel_orders_sync_enabled=_env_bool("CHECKSTOCK_FUNNEL_ORDERS_SYNC_ENABLED", True),
            unit_economics_1c_price_sync_enabled=_env_bool(
                "CHECKSTOCK_UNIT_ECONOMICS_1C_PRICE_SYNC_ENABLED", True
            ),
            wb_hourly_prices_enabled=_env_bool("CHECKSTOCK_WB_HOURLY_PRICES_ENABLED", True),
            unit_economics_1c_source_sync_hour=_env_int(
                "CHECKSTOCK_UNIT_ECONOMICS_1C_SOURCE_SYNC_HOUR", 2, maximum=23
            ),
            ftp_export_enabled=_env_bool("CHECKSTOCK_FTP_EXPORT_ENABLED", True),
            ftp_export_start_hour=_env_int("CHECKSTOCK_FTP_EXPORT_START_HOUR", 3, maximum=23),
            ftp_export_start_minute=_env_int("CHECKSTOCK_FTP_EXPORT_START_MINUTE", 15, maximum=59),
            ftp_export_deadline_hour=_env_int(
                "CHECKSTOCK_FTP_EXPORT_DEADLINE_HOUR", 6, minimum=1, maximum=23
            ),
            ftp_export_retry_interval_seconds=_env_int(
                "CHECKSTOCK_FTP_EXPORT_RETRY_INTERVAL_SECONDS", 20 * 60, minimum=60
            ),
            ftp_timeout_seconds=_env_int("CHECKSTOCK_FTP_TIMEOUT_SECONDS", 60, minimum=1),
            ftp_host_wb=os.getenv("CHECKSTOCK_FTP_HOST_WB", "").strip(),
            ftp_user_wb=os.getenv("CHECKSTOCK_FTP_USER_WB", "").strip(),
            ftp_password_wb=os.getenv("CHECKSTOCK_FTP_PASSWORD_WB", ""),
            ftp_host_ozon=os.getenv("CHECKSTOCK_FTP_HOST_OZON", "").strip(),
            ftp_user_ozon=os.getenv("CHECKSTOCK_FTP_USER_OZON", "").strip(),
            ftp_password_ozon=os.getenv("CHECKSTOCK_FTP_PASSWORD_OZON", ""),
            ftp_tls=_env_choice(
                "CHECKSTOCK_FTP_TLS",
                "auto",
                {"auto", "on", "off"},
                aliases={
                    "1": "on",
                    "true": "on",
                    "yes": "on",
                    "0": "off",
                    "false": "off",
                    "no": "off",
                },
            ),
            ftp_mode=_env_choice("CHECKSTOCK_FTP_MODE", "auto", {"auto", "passive", "active"}),
            ftp_prot=_env_choice("CHECKSTOCK_FTP_PROT", "auto", {"auto", "private", "clear"}),
            token_check_interval_seconds=_env_int(
                "CHECKSTOCK_TOKEN_CHECK_INTERVAL_SECONDS", 24 * 60 * 60, minimum=1
            ),
            unit_economics_1c_price_sync_startup_delay_seconds=_env_int(
                "CHECKSTOCK_UNIT_ECONOMICS_1C_PRICE_SYNC_STARTUP_DELAY_SECONDS", 5, minimum=0
            ),
            wb_advertising_sync_startup_delay_seconds=_env_int(
                "CHECKSTOCK_WB_ADVERTISING_SYNC_STARTUP_DELAY_SECONDS", 10, minimum=0
            ),
            auto_sync_interval_seconds=_env_int("CHECKSTOCK_AUTO_SYNC_INTERVAL_SECONDS", 30 * 60, minimum=1),
            catalog_sync_hour=_env_int("CHECKSTOCK_CATALOG_SYNC_HOUR", 3, maximum=23),
            wb_advertising_sync_interval_seconds=_env_int(
                "CHECKSTOCK_WB_ADVERTISING_SYNC_INTERVAL_SECONDS", 15 * 60, minimum=1
            ),
            wb_funnel_orders_sync_interval_seconds=_env_int(
                "CHECKSTOCK_WB_FUNNEL_ORDERS_SYNC_INTERVAL_SECONDS", 15 * 60, minimum=1
            ),
            unit_economics_1c_price_sync_interval_seconds=_env_int(
                "CHECKSTOCK_UNIT_ECONOMICS_1C_PRICE_SYNC_INTERVAL_SECONDS",
                2 * 60 * 60,
                minimum=1,
            ),
            unit_economics_1c_wallet_sync_interval_seconds=_env_int(
                "CHECKSTOCK_UNIT_ECONOMICS_1C_WALLET_SYNC_INTERVAL_SECONDS",
                5 * 60,
                minimum=1,
            ),
            wb_hourly_prices_interval_seconds=_env_int(
                "CHECKSTOCK_WB_HOURLY_PRICES_INTERVAL_SECONDS", 60 * 60, minimum=1
            ),
            wb_storefront_dest=os.getenv("CHECKSTOCK_WB_STOREFRONT_DEST", "-1257786").strip() or "-1257786",
            wb_storefront_batch_size=_env_int(
                "CHECKSTOCK_WB_STOREFRONT_BATCH_SIZE", 1_000, minimum=1, maximum=1_000
            ),
            wb_storefront_auto_refresh=_env_bool("CHECKSTOCK_WB_STOREFRONT_AUTO_REFRESH", True),
            wb_storefront_browser_headless=_env_bool("CHECKSTOCK_WB_BROWSER_HEADLESS", True),
            wb_storefront_browser_no_sandbox=_env_bool("CHECKSTOCK_WB_BROWSER_NO_SANDBOX", False),
            session_ttl_days=_env_int("CHECKSTOCK_SESSION_TTL_DAYS", 14, minimum=1),
            session_cookie_secure=_env_bool("CHECKSTOCK_SESSION_COOKIE_SECURE", False),
            ui_origin=os.getenv("CHECKSTOCK_UI_ORIGIN", "").strip() or None,
            legacy_origin=os.getenv("CHECKSTOCK_LEGACY_ORIGIN", "").strip() or None,
            pbkdf2_iterations=_env_int(
                "CHECKSTOCK_PBKDF2_ITERATIONS",
                200_000,
                minimum=MIN_PBKDF2_ITERATIONS,
                maximum=MAX_PBKDF2_ITERATIONS,
            ),
            warehouse_display_limit=_env_int("CHECKSTOCK_WAREHOUSE_DISPLAY_LIMIT", 8, minimum=1),
            operation_history_limit=_env_int("CHECKSTOCK_OPERATION_HISTORY_LIMIT", 500, minimum=1),
            ff_import_timeout_seconds=_env_int("CHECKSTOCK_FF_IMPORT_TIMEOUT_SECONDS", 30, minimum=1),
            wb_request_timeout_seconds=_env_int("CHECKSTOCK_WB_REQUEST_TIMEOUT_SECONDS", 30, minimum=1),
            ozon_request_timeout_seconds=_env_int("CHECKSTOCK_OZON_REQUEST_TIMEOUT_SECONDS", 60, minimum=1),
            ozon_logistics_request_interval_seconds=float(
                os.getenv("CHECKSTOCK_OZON_LOGISTICS_REQUEST_INTERVAL_SECONDS", "2")
            ),
            ozon_logistics_request_attempts=_env_int(
                "CHECKSTOCK_OZON_LOGISTICS_REQUEST_ATTEMPTS", 20, minimum=1, maximum=20
            ),
            ozon_storage_request_interval_seconds=float(
                os.getenv("CHECKSTOCK_OZON_STORAGE_REQUEST_INTERVAL_SECONDS", "1")
            ),
            yandex_request_timeout_seconds=_env_int(
                "CHECKSTOCK_YANDEX_REQUEST_TIMEOUT_SECONDS", 60, minimum=1
            ),
            wb_request_attempts=_env_int("CHECKSTOCK_WB_REQUEST_ATTEMPTS", 3, minimum=1, maximum=20),
            ozon_request_attempts=_env_int("CHECKSTOCK_OZON_REQUEST_ATTEMPTS", 5, minimum=1, maximum=20),
            yandex_request_attempts=_env_int("CHECKSTOCK_YANDEX_REQUEST_ATTEMPTS", 4, minimum=1, maximum=20),
            wb_retry_backoff_seconds=_env_int("CHECKSTOCK_WB_RETRY_BACKOFF_SECONDS", 5, minimum=0),
            ozon_retry_backoff_seconds=_env_int("CHECKSTOCK_OZON_RETRY_BACKOFF_SECONDS", 5, minimum=0),
            yandex_retry_backoff_seconds=_env_int("CHECKSTOCK_YANDEX_RETRY_BACKOFF_SECONDS", 5, minimum=0),
            wb_sales_max_pages=_env_int("CHECKSTOCK_WB_SALES_MAX_PAGES", 30, minimum=1),
            rnp_report_download_timeout_seconds=_env_int(
                "CHECKSTOCK_RNP_REPORT_DOWNLOAD_TIMEOUT_SECONDS", 45, minimum=1
            ),
            rnp_report_poll_attempts=_env_int("CHECKSTOCK_RNP_REPORT_POLL_ATTEMPTS", 18, minimum=1),
            rnp_report_poll_interval_seconds=_env_int(
                "CHECKSTOCK_RNP_REPORT_POLL_INTERVAL_SECONDS", 1, minimum=0
            ),
        )


settings = Settings.from_env()
