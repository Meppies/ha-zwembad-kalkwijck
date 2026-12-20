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
class Activity:
    """A weekly class; sessions pair a weekday (0 is Monday) with a period."""

    key: str
    name: str
    group: str | None
    description: str | None
    sessions: tuple[tuple[int, Slot], ...]


@dataclass(frozen=True, slots=True)
class SpecialEvent:
    """A dated activity from a holiday programme."""

    day: date
    name: str
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class Programme:
    """A holiday programme page: dated activities, closed days and notes."""

    title: str
    url: str
    events: tuple[SpecialEvent, ...]
    closed: tuple[NoticeItem, ...]
    notes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Price:
    """One line of a price table; amount is None when no figure was read."""

    name: str
    text: str
    amount: float | None


@dataclass(frozen=True, slots=True)
class PriceCategory:
    """One price table of the page."""

    name: str
    prices: tuple[Price, ...]


@dataclass(frozen=True, slots=True)
class PoolData:
    """Everything read from the pages in one update."""

    pools: tuple[Pool, ...]
    notice: Notice | None
    remarks: tuple[str, ...]
    activities: tuple[Activity, ...] = ()
    programmes: tuple[Programme, ...] = ()
    prices: tuple[PriceCategory, ...] = ()

    def pool(self, key: str) -> Pool | None:
        """Return the pool with this key, if the page still lists it."""
        return next((pool for pool in self.pools if pool.key == key), None)

    @property
    def adjustments(self) -> tuple[NoticeItem, ...]:
        """Return every dated change: notice lines and holiday closing days."""
        notice = self.notice.items if self.notice else ()
        return (*notice, *(item for programme in self.programmes for item in programme.closed))
