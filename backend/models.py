"""Typed domain models for records loaded from the SQLite database."""
from dataclasses import dataclass
from typing import Any


def _values(row: Any) -> dict:
    return dict(row)


@dataclass(frozen=True, slots=True)
class Apartment:
    id: int
    number: str
    floor_id: int
    floor: str

    @classmethod
    def from_row(cls, row: Any) -> "Apartment":
        return cls(**_values(row))


@dataclass(frozen=True, slots=True)
class Subscription:
    id: int
    apartment_id: int
    month: int
    year: int
    amount_cents: int
    paid_on: str

    @classmethod
    def from_row(cls, row: Any) -> "Subscription":
        return cls(**_values(row))


@dataclass(frozen=True, slots=True)
class Expense:
    id: int
    description: str
    amount_cents: int
    spent_on: str
    created_at: str

    @classmethod
    def from_row(cls, row: Any) -> "Expense":
        return cls(**_values(row))
