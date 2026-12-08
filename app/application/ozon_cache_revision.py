from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class ReportFileVersion:
    device: int
    inode: int
    size: int
    modified_ns: int
    changed_ns: int


@dataclass(frozen=True, slots=True)
class AdvertisingInputVersion:
    daily: ReportFileVersion | None = None
    wal: ReportFileVersion | None = None
    credentials: ReportFileVersion | None = None


@dataclass(frozen=True, slots=True)
class ReportSourceVersion:
    source: str
    store: str
    version: int


@dataclass(frozen=True, slots=True)
class ReportRevision:
    imports: tuple[tuple[str, str], ...]
    marker: UUID | None
    stores: tuple[tuple[str, str], ...] = ()
    advertising: AdvertisingInputVersion = AdvertisingInputVersion()
    sources: tuple[ReportSourceVersion, ...] = ()

    def scoped(self, stores: tuple[str, ...]) -> "ReportRevision":
        return ReportRevision(
            self.imports,
            self.marker,
            tuple(pair for pair in self.stores if pair[0] in stores),
            self.advertising,
            tuple(item for item in self.sources if not item.store or item.store in stores),
        )
