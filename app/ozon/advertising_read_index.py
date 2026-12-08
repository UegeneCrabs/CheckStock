from collections.abc import Mapping
from dataclasses import dataclass

from app.dto.ozon_advertising import (
    AdvertisingFact,
    AdvertisingPeriod,
    AdvertisingSourceDay,
    PerformanceCampaign,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class AdvertisingDayIndex:
    source: AdvertisingSourceDay
    facts: Mapping[str | None, tuple[AdvertisingFact, ...]]
    unallocated: AdvertisingSourceDay


class AdvertisingReadIndex:
    def __init__(self, sources: tuple[AdvertisingSourceDay, ...]):
        days: list[AdvertisingDayIndex] = []
        campaign_batches: dict[int, tuple[PerformanceCampaign, ...]] = {}
        for source in sources:
            facts: dict[str | None, list[AdvertisingFact]] = {}
            snapshot = source.snapshot
            if snapshot is not None:
                for fact in snapshot.facts:
                    facts.setdefault(fact.article, []).append(fact)
                identity = id(snapshot.campaigns)
                if identity not in campaign_batches:
                    campaigns: dict[tuple[str, str], PerformanceCampaign] = {}
                    for campaign in snapshot.campaigns:
                        campaigns.setdefault((campaign.adv_object_type, campaign.payment_type), campaign)
                    campaign_batches[identity] = tuple(campaigns.values())
                source = source.model_copy(
                    update={"snapshot": snapshot.model_copy(update={"campaigns": campaign_batches[identity]})}
                )
            unallocated = tuple(facts.get(None, ()))
            default = source
            if (snapshot := source.snapshot) is not None and len(unallocated) != len(snapshot.facts):
                default = source.model_copy(
                    update={"snapshot": snapshot.model_copy(update={"facts": unallocated})}
                )
            days.append(
                AdvertisingDayIndex(
                    source=source,
                    facts={key: tuple(rows) for key, rows in facts.items()},
                    unallocated=default,
                )
            )
        self.days = tuple(days)

    def unallocated(self) -> tuple[AdvertisingSourceDay, ...]:
        return tuple(day.unallocated for day in self.days)

    def article(
        self, article: str, period: AdvertisingPeriod | None = None
    ) -> tuple[AdvertisingSourceDay, ...]:
        return tuple(
            day.source.model_copy(
                update={
                    "snapshot": snapshot.model_copy(
                        update={"facts": day.facts.get(article, ()) + day.facts.get(None, ())}
                    )
                }
            )
            if (snapshot := day.source.snapshot) is not None and article in day.facts
            else day.unallocated
            for day in self.days
            if period is None or period.start <= day.source.day <= period.end
        )
