"""Private, paired original photographs for a device-disjoint appearance study."""

from datetime import date
from typing import Literal, Self

from pydantic import Field, model_validator

from pharmacy_mcp.domain.models.appearance import Digest, PhotoRecord, Strict


class Capture(Strict):
    unit: str = Field(pattern=r"^U[0-9]{5}$")
    device: str = Field(pattern=r"^D[0-9]{3}$")
    session: str = Field(pattern=r"^S[0-9]{5}$")
    lot: str = Field(pattern=r"^L[0-9]{5}$")
    operator: str = Field(pattern=r"^P[0-9]{3}$")
    role: Literal["gallery", "known", "unseen"]
    row: int = Field(gt=0)
    permit: str
    observed: date
    lighting: Literal["diffuse", "daylight", "warm"]
    background: Literal["gray", "white", "dark"]
    package_sha256: Digest
    front: Digest
    back: Digest

    def record(self, side: Literal["front", "back"]) -> PhotoRecord:
        return PhotoRecord(
            row=self.row,
            permit=self.permit,
            observed=self.observed.isoformat(),
            source="original",
            view=side,
            attribution=self.operator,
            license="private",
            sha256=self.front if side == "front" else self.back,
            locator=f"{self.unit}_{side}",
        )


class CaptureStudy(Strict):
    protocol: Literal["tw-capture-v1"]
    kind: Literal["synthetic", "pilot", "held_out"]
    snapshot: Digest
    reviewer: str = Field(pattern=r"^P[0-9]{3}$")
    package_and_lot_checked: Literal[True]
    rights_and_privacy_checked: Literal[True]
    unmodified: Literal[True]
    captures: list[Capture] = Field(min_length=3)

    @model_validator(mode="after")
    def validate_split(self) -> Self:
        roles = {x.role for x in self.captures}
        if roles != {"gallery", "known", "unseen"}:
            raise ValueError("Require gallery, known and unseen examples.")
        gallery = {x.permit for x in self.captures if x.role == "gallery"}
        units = set()
        images: set[str] = set()
        packages: dict[str, tuple[int, str, str]] = {}
        partitions: dict[tuple[str, ...], bool] = {}
        for c in self.captures:
            c.record("front")
            if self.reviewer == c.operator:
                raise ValueError("Require independent package review.")
            if (
                c.unit in units
                or c.front == c.back
                or images.intersection((c.front, c.back))
            ):
                raise ValueError("Reused unit or file.")
            units.add(c.unit)
            images.update((c.front, c.back))
            product = (c.row, c.permit, c.lot)
            if packages.setdefault(c.package_sha256, product) != product:
                raise ValueError("Package linked to inconsistent products or lots.")
            if (c.permit in gallery) != (c.role != "unseen"):
                raise ValueError("Incorrect gallery membership.")
            reference = c.role == "gallery"
            for key in (
                ("device", c.device),
                ("session", c.session),
                ("lot", c.permit, c.lot),
                ("package", c.package_sha256),
            ):
                if partitions.setdefault(key, reference) != reference:
                    raise ValueError("Gallery and probes overlap.")
        if {x.device for x in self.captures if x.role == "known"} != {
            x.device for x in self.captures if x.role == "unseen"
        }:
            raise ValueError(
                "Include both known and unseen probes for each evaluation device."
            )
        if images.intersection(packages):
            raise ValueError("Package proof cannot be a study photograph.")
        return self
