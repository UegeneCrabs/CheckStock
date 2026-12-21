from datetime import date
from typing import Annotated, Literal

from pydantic import ConfigDict, Field, FiniteFloat, field_validator

from app.core.constants import WB_ANALYZER
from app.dto.common import DtoModel


class UnitEconomicsPageQuery(DtoModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=False)

    data: str = ""
    store: str = ""
    article: str = ""
    period_days: str | None = None
    date_from: str | None = None
    date_to: str | None = None


class WbEconomicsPageQuery(UnitEconomicsPageQuery):
    commissions: str = ""


TargetRoiCode = Literal["A", "B", "C", "D", "F", "NEW", "U"]
TargetRoiPercent = Annotated[float, Field(ge=0, le=1_000_000, allow_inf_nan=False)]
DEFAULT_TARGET_ROI_BY_CODE: dict[TargetRoiCode, float] = {
    "A": 20,
    "B": 30,
    "C": 50,
    "D": 0,
    "F": 50,
    "NEW": 50,
    "U": 20,
}


class UnitEconomics1CTargetRoiValues(DtoModel):
    target_roi_by_code: dict[TargetRoiCode, TargetRoiPercent] = Field(
        default_factory=lambda: dict(DEFAULT_TARGET_ROI_BY_CODE)
    )

    @field_validator("target_roi_by_code")
    @classmethod
    def complete_target_roi_by_code(cls, values: dict) -> dict:
        return {**DEFAULT_TARGET_ROI_BY_CODE, **values}


class WbHourlyDCoefficient(DtoModel):
    hour: int = Field(ge=WB_ANALYZER.first_hour, le=23, strict=True)
    value: float = Field(ge=0, le=WB_ANALYZER.max_d, allow_inf_nan=False)


class WbHourlyDValues(DtoModel):
    hourly_d_coefficients: tuple[WbHourlyDCoefficient, ...] = Field(
        default_factory=lambda: tuple(
            WbHourlyDCoefficient(hour=hour, value=value)
            for hour, value in enumerate(WB_ANALYZER.hourly_d, start=WB_ANALYZER.first_hour)
        ),
        min_length=len(WB_ANALYZER.hourly_d),
        max_length=len(WB_ANALYZER.hourly_d),
    )

    @field_validator("hourly_d_coefficients")
    @classmethod
    def complete_hours(cls, values: tuple[WbHourlyDCoefficient, ...]) -> tuple[WbHourlyDCoefficient, ...]:
        if len({item.hour for item in values}) != len(WB_ANALYZER.hourly_d):
            raise ValueError("Each hour from 8 to 23 must occur exactly once")
        return tuple(sorted(values, key=lambda item: item.hour))

    def coefficient_at_hour(self, hour: int) -> float:
        return next(
            (item.value for item in self.hourly_d_coefficients if item.hour == hour), WB_ANALYZER.fallback_d
        )


class UnitEconomics1CCabinetValues(UnitEconomics1CTargetRoiValues, WbHourlyDValues):
    target_drr_percent: float = Field(default=8, ge=0, le=100)
    target_roi_percent: float = Field(default=50, ge=0, le=1_000_000)
    buyout_period_days: int = Field(default=14, ge=1, le=29)
    default_buyout_percent: float | None = Field(default=None, ge=0.01, le=100)
    acceptance_coefficient: float = Field(default=0, ge=0, le=1_000_000)
    wb_extra_tariff_percent: float = Field(default=0, ge=0, le=1_000_000)
    acquiring_percent: float = Field(default=3.8, ge=0, le=100)
    team_commission_percent: float = Field(default=0, ge=0, le=100)
    vat_percent: float = Field(default=9, ge=0, le=100)
    usn_percent: float = Field(default=0, ge=0, le=100)
    osno_percent: float = Field(default=0, ge=0, le=100)
    tax_system: Literal["usn", "osno"] = "usn"


class UnitEconomics1CCabinetSettingsRequest(UnitEconomics1CCabinetValues):
    pass


class UnitEconomics1CCabinetSettingsWebRequest(UnitEconomics1CTargetRoiValues, WbHourlyDValues):
    target_drr_percent: float = Field(default=8, ge=0, le=100)
    target_roi_percent: float = Field(default=50, ge=0, le=1_000_000)
    buyout_period_days: int = Field(default=14, ge=1, le=29)
    default_buyout_percent: float | None = Field(default=None, ge=0.01, le=100)
    acceptance_coefficient: float = Field(default=0, ge=0, le=1_000_000)
    wb_extra_tariff_percent: float = Field(default=0, ge=0, le=1_000_000)
    acquiring_percent: float = Field(default=3.8, ge=0, le=100)
    vat_percent: float = Field(default=9, ge=0, le=100)
    usn_percent: float = Field(default=0, ge=0, le=100)
    osno_percent: float = Field(default=0, ge=0, le=100)
    tax_system: Literal["usn", "osno"] = "usn"


class UnitEconomics1CCabinetSettings(UnitEconomics1CCabinetValues):
    store_slug: str = Field(min_length=1, max_length=100)
    marketplace: Literal["WB"] = "WB"
    updated_at: str | None = None
    updated_by_user_id: int | None = None
    updated_by_name: str | None = None


class UnitEconomics1CCalculatorVerification(DtoModel):
    store_slug: str = Field(min_length=1, max_length=100)
    values: dict[str, FiniteFloat | None]
    tax_system: Literal["usn", "osno"] = "usn"
    turnover_days: FiniteFloat | None = None
    acquiring_percent: FiniteFloat | None = None
    purchase_cost: FiniteFloat | None = None


class UnitEconomics1CProductValues(DtoModel):
    delivery_wb_rub: float = Field(default=0, ge=0, le=1_000_000)
    return_cost_rub: float = Field(default=0, ge=0, le=1_000_000)
    volume_l: float = Field(default=0, ge=0, le=1_000_000)
    storage_wb_rub: float = Field(default=0, ge=0, le=1_000_000)


class UnitEconomics1CProductSettingsRequest(UnitEconomics1CProductValues):
    article: str = Field(min_length=1, max_length=500)


class UnitEconomics1CProductSettings(UnitEconomics1CProductValues):
    target_drr_percent: float | None = Field(default=None, ge=0, le=100)
    target_roi_percent: float | None = Field(default=None, ge=0, le=1_000_000)
    store_slug: str = Field(min_length=1, max_length=100)
    article: str = Field(min_length=1, max_length=500)
    marketplace: Literal["WB"] = "WB"
    updated_at: str | None = None
    updated_by_user_id: int | None = None
    updated_by_name: str | None = None


class YandexBuyoutSettingsRequest(DtoModel):
    buyout_period_days: int = Field(ge=1, le=29)
    default_buyout_percent: float | None = Field(default=None, gt=0, le=100, allow_inf_nan=False)


class UnitEconomics1CProductTargetRequest(DtoModel):
    article: str = Field(min_length=1, max_length=500)
    target_drr_percent: float = Field(ge=0, le=100)
    target_roi_percent: float = Field(ge=0, le=1_000_000)


class UnitEconomics1CTargetPriceExportRow(DtoModel):
    store_slug: str = Field(min_length=1, max_length=100)
    store_name: str = Field(default="", max_length=500)
    code: str = Field(default="", max_length=100)
    name: str = Field(default="", max_length=2_000)
    article: str = Field(default="", max_length=500)
    current_price: float | None = None
    current_drr: float | None = None
    current_roi: float | None = None
    target_price: float | None = None
    target_drr: float | None = None
    target_roi: float | None = None


class UnitEconomics1CTargetPriceExportRequest(DtoModel):
    period_from: date | None = None
    period_to: date | None = None
    rows: tuple[UnitEconomics1CTargetPriceExportRow, ...] = Field(max_length=20_000)


class UnitEconomics1CPriceChange(DtoModel):
    store_slug: str = Field(min_length=1, max_length=100)
    article: str = Field(min_length=1, max_length=500)
    target_price: float = Field(gt=0, le=1_000_000_000)
    target_kind: Literal["retail", "spp", "wallet"] = "retail"


class UnitEconomics1CPriceChangeRequest(DtoModel):
    data: tuple[UnitEconomics1CPriceChange, ...] = Field(min_length=1, max_length=1)
