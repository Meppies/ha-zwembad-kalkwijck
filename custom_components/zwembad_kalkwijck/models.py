"""Data models for the opening hours read from the page."""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, slots=True)
class Slot:
    """One opening period on a day, in minutes after midnight."""

    start: int
    end: int
    label: str | None = None


@dataclass(frozen=True, slots=True)
class Pool:
    """A pool with its regular week; index 0 of week is Monday."""

    key: str
    name: str
    week: tuple[tuple[Slot, ...], ...]


@dataclass(frozen=True, slots=True)
class NoticeItem:
    """One line of the notice, with what could be read from it."""

    text: str
    day: date | None = None
    heading: str | None = None
    closures: tuple[tuple[int, int], ...] = ()
    openings: tuple[Slot, ...] = ()
    unprocessed: tuple[str, ...] = ()

    @property
    def applied(self) -> bool:
        """Return whether this line changes the schedule."""
        return self.day is not None and bool(self.closures or self.openings)


@dataclass(frozen=True, slots=True)
class Notice:
    """The banner with adjusted opening hours."""

    title: str | None
    items: tuple[NoticeItem, ...]
    paragraphs: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PoolData:
    """Everything read from the page in one fetch."""

    pools: tuple[Pool, ...]
    notice: Notice | None
    remarks: tuple[str, ...]

    def pool(self, key: str) -> Pool | None:
        """Return the pool with this key, if the page still lists it."""
        return next((pool for pool in self.pools if pool.key == key), None)
