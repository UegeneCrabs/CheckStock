from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Self

from pydantic import Field, model_validator

from app.core.constants import (
    OZON_ANALYTICS,
    OZON_CABINET,
    OZON_SCENARIO,
    OzonAnalyticsReason,
    OzonBuyoutState,
    OzonRoiCode,
)
from app.dto.common import DtoModel

Percent = Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)]
RoiPercent = Annotated[float, Field(ge=0, le=OZON_CABINET.max_roi_percent, allow_inf_nan=False)]
ForecastCoefficient = Annotated[float, Field(strict=True, ge=0, le=OZON_ANALYTICS.max_d, allow_inf_nan=False)]


class OzonHourlyD(DtoModel):
    hour: int = Field(strict=True, ge=0, lt=OZON_ANALYTICS.hours)
    value: ForecastCoefficient | None = None


class OzonCabinetForecast(DtoModel):
    hourly_d_coefficients: tuple[OzonHourlyD, ...] = Field(
        default_factory=lambda: tuple(OzonHourlyD(hour=hour) for hour in range(OZON_ANALYTICS.hours))
    )

    @model_validator(mode="after")
    def complete_hours(self) -> Self:
        if len(self.hourly_d_coefficients) != OZON_ANALYTICS.hours or {
            item.hour for item in self.hourly_d_coefficients
        } != set(range(OZON_ANALYTICS.hours)):
            raise ValueError(OzonAnalyticsReason.INVALID_FORECAST)
        return self

    def coefficient_at_hour(self, hour: int) -> float | None:
        return next((item.value for item in self.hourly_d_coefficients if item.hour == hour), None)


class OzonCabinetGoals(DtoModel):
    target_drr_percent: Percent = 0
    target_roi_percent: RoiPercent = OZON_CABINET.default_roi_percent
    target_roi_by_code: dict[OzonRoiCode, RoiPercent | None] = Field(
        default_factory=lambda: dict[OzonRoiCode, float | None](OZON_CABINET.roi_by_code)
    )

    @model_validator(mode="after")
    def complete_codes(self) -> Self:
        if set(self.target_roi_by_code) != set(OzonRoiCode):
            raise ValueError("All ROI codes are required")
        return self


class OzonBuyoutSettings(DtoModel):
    period_days: int = Field(default=OZON_CABINET.default_period_days, ge=1, le=OZON_CABINET.max_period_days)
    default_percent: Annotated[float, Field(gt=0, le=100, allow_inf_nan=False)] | None = None


class OzonCabinetExpenses(DtoModel):
    acquiring_percent: Percent | None = None
    unallocated_percent: Percent = 0
    vat_percent: Percent | None = None
    usn_percent: Percent | None = None


class OzonCabinetValues(DtoModel):
    goals: OzonCabinetGoals = OzonCabinetGoals()
    buyout: OzonBuyoutSettings = OzonBuyoutSettings()
    expenses: OzonCabinetExpenses = OzonCabinetExpenses()
    forecast: OzonCabinetForecast = OzonCabinetForecast()


class OzonCabinetRecord(DtoModel):
    store_slug: str
    revision: int = 0
    values: OzonCabinetValues = OzonCabinetValues()
    updated_at: datetime | None = None
    updated_by: str | None = None


class OzonTeamCommission(DtoModel):
    percent: float | None = None
    values: tuple[float, ...] = ()
    products: int = 0
    missing_products: int = 0
    updated_at: datetime | None = None


class OzonCabinetView(OzonCabinetRecord):
    store_name: str
    team_commission: OzonTeamCommission = OzonTeamCommission()


class OzonCabinets(DtoModel):
    items: tuple[OzonCabinetView, ...]


class OzonCabinetUpdate(DtoModel):
    revision: int = Field(strict=True, ge=0, le=OZON_ANALYTICS.max_version)
    goals: OzonCabinetGoals | None = None
    buyout: OzonBuyoutSettings | None = None
    expenses: OzonCabinetExpenses | None = None
    forecast: OzonCabinetForecast | None = None

    @model_validator(mode="after")
    def one_section(self) -> Self:
        if sum(value is not None for value in (self.goals, self.buyout, self.expenses, self.forecast)) != 1:
            raise ValueError("Exactly one settings section is required")
        if self.buyout is not None and self.buyout.period_days != OZON_CABINET.default_period_days:
            raise ValueError("Ozon buyout period must be 30 completed days")
        return self


class OzonCabinetSave(DtoModel):
    store_slug: str
    change: OzonCabinetUpdate
    user_name: str
    saved_at: datetime


class OzonFboCostBasis(DtoModel):
    ordered: int = Field(ge=0)
    cancelled: int = Field(ge=0)
    buyout_percent: Percent | None

    @property
    def expected_units(self) -> Decimal | None:
        orders = self.ordered - self.cancelled
        if orders == 0:
            return Decimal(0)
        if orders < 0 or self.buyout_percent is None:
            return None
        return orders * Decimal(str(self.buyout_percent)) / OZON_CABINET.percent_factor

    def unit_cost(self, expenses: Decimal) -> Decimal | None:
        units = self.expected_units
        if units is None or units <= 0:
            return None
        return (expenses / units).quantize(Decimal(OZON_SCENARIO.money_quantum), rounding=ROUND_HALF_UP)


class OzonBuyoutProduct(DtoModel):
    article: str
    fbo_ordered: int | None = None
    fbo_cancelled: int | None = None
    received: int
    cancelled: int
    unknown_cancelled: int = 0
    returned: int = 0
    percent: float | None


class OzonBuyoutSnapshot(DtoModel):
    formula_version: int = OZON_CABINET.legacy_buyout_formula_version
    store_slug: str
    day: date
    period_from: date
    period_to: date
    observed_at: datetime
    products: tuple[OzonBuyoutProduct, ...]
    state: OzonBuyoutState
    missing_dates: tuple[date, ...] = ()
    error: str | None = None


class OzonEffectiveBuyout(DtoModel):
    percent: float | None = None
    actual_percent: float | None = None
    default_applied: bool = False
    state: OzonBuyoutState = OzonBuyoutState.MISSING
    stale: bool = False
    error: str | None = None
    period_from: date | None = None
    period_to: date | None = None
    observed_at: datetime | None = None
    received: int | None = None
    cancelled: int | None = None
    unknown_cancelled: int = 0
    returned: int | None = None
    retained: int | None = None


class OzonProductGoals(DtoModel):
    target_drr_percent: Percent | None = None
    target_roi_percent: RoiPercent | None = None


class OzonEffectiveParameters(DtoModel):
    target_drr_percent: float
    target_roi_percent: float
    expenses: OzonCabinetExpenses
    buyout: OzonEffectiveBuyout


class OzonBuyoutSyncResult(DtoModel):
    stores: int = 0
    products: int = 0
    error: str | None = None
