"""Pharmacology indexed by curated ingredient code and source spelling."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from pharmacy_mcp.domain.models.tw_graph import normalize

Record = dict[str, Any]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ProfileFilters(Strict):
    compare_permit: str | None = Field(default=None, min_length=1, max_length=64)
    interactor: str | None = Field(default=None, min_length=1, max_length=120)


class Ingredient(Strict):
    names: dict[str, str] = Field(min_length=1)
    target: str | None
    action: str
    active_entity: str
    prodrug: bool
    label: str


class Reference(Strict):
    label_id: str
    version: str
    composition: list[str] = Field(min_length=1)
    fields_sha256: dict[str, str]
    form: str
    route: str
    indication: str
    renal: str
    hepatic: str
    pediatric: str


class Profiles(Strict):
    version: Literal["tw-profile/1"]
    observed: str
    mapping_source: Record
    ingredients: dict[str, Ingredient]
    references: dict[str, Reference]

    def check_sources(self, labels: Record) -> None:
        seen: set[str] = set()
        for drug, item in self.ingredients.items():
            ref = self.references[item.label]
            if drug not in ref.composition or seen.intersection(item.names):
                raise ValueError("Inconsistent ingredient crosswalk")
            seen.update(item.names)
        for key, reference in self.references.items():
            label = labels[key]
            if (
                label["id"] != reference.label_id
                or label["version"] != reference.version
                or label["jurisdiction"] != "US"
            ):
                raise ValueError("Unverified label version")

    def resolve(self, record: Record) -> Record:
        edges = record["edges"]
        components = []
        crosswalk = {
            code: (normalize(spelling), ingredient)
            for ingredient, item in self.ingredients.items()
            for code, spelling in item.names.items()
        }
        for edge in edges:
            if edge["source"] != 43:
                continue
            attrs = edge["attributes"]
            code = attrs["成分代碼"]
            name = normalize(attrs["成分名稱"])
            match = crosswalk.get(code)
            if not code or not name:
                status = "missing_identifier"
            elif not match:
                status = "uncurated_code"
            elif match[0] != name:
                status = "name_mismatch"
            else:
                status = "matched"
            components.append(
                {
                    "row": edge["row"],
                    "raw": attrs,
                    "ingredient": match[1] if match and status == "matched" else None,
                    "mapping_status": status,
                }
            )
        known = sorted({x["ingredient"] for x in components if x["ingredient"]})
        if record["edges_truncated"]:
            reason = "truncated"
        elif not components or not known:
            reason = "unknown"
        elif any(not x["ingredient"] for x in components):
            reason = "incomplete"
        elif len(components) != len(known) or len(known) > 4:
            reason = "ambiguous"
        else:
            reason = "mapped"
        forms = sorted(
            {
                e["attributes"]["劑型"]
                for e in edges
                if e["source"] in (36, 37) and e["attributes"].get("劑型")
            }
        )
        routes = [
            f
            for f in record["facts"]
            if f["kind"] == "route" and f["origin"] == "label"
        ]
        route = (
            routes[0]["concept"]
            if len(routes) == 1
            and routes[0]["assertion"] == "affirmed"
            and not record["facts_truncated"]
            else None
        )
        result: Record = {
            "permit": record["permit"],
            "mapping": reason,
            "components": components,
            "tw_forms": forms,
            "tw_route_candidate": route,
            "taiwan_candidates": record["facts"],
            "facts_truncated": record["facts_truncated"],
            "lifecycle": [
                e for e in edges if e["source"] in (34, 36, 37, 104, 105, 106)
            ],
            "insert_links": [e for e in edges if e["source"] == 39],
            "mechanisms": {},
            "us_references": {},
            "interaction_queries": [],
        }
        if reason != "mapped":
            return result
        for name in known:
            item = self.ingredients[name]
            result["mechanisms"][name] = {
                **item.model_dump(exclude={"names"}),
                "section": "12.1",
            }
            result["interaction_queries"].append(
                {"query": name, "sources": ["ddi-evidence"]}
            )
            ref = self.references[item.label]
            if (
                (not routes or route == ref.route)
                and not record["facts_truncated"]
                and sorted(ref.composition) == known
                and len(forms) == 1
                and forms[0] in {"膜衣錠", "錠劑", "糖衣錠"}
            ):
                result["us_references"][item.label] = {
                    **ref.model_dump(),
                    "sections": {
                        "form": "3",
                        "route": "openfda.route",
                        "indication": "1",
                        "renal": "8.6",
                        "hepatic": "8.7",
                        "pediatric": "8.4",
                    },
                }
        return result


def compare_profiles(left: Record, right: Record) -> Record:
    if left["mapping"] != "mapped" or right["mapping"] != "mapped":
        return {"status": "insufficient_mapping"}
    rows = []
    for a, x in left["mechanisms"].items():
        for b, y in right["mechanisms"].items():
            target = "unknown"
            if x["target"] and y["target"]:
                target = "same" if x["target"] == y["target"] else "different"
            rows.append(
                {
                    "left": a,
                    "right": b,
                    "same_ingredient": a == b,
                    "target": target,
                    "same_target_action": x["action"] == y["action"]
                    if target == "same"
                    else None,
                    "prodrug_difference": x["prodrug"] != y["prodrug"],
                }
            )
    return {
        "status": "research_only",
        "components": rows,
        "therapeutic_equivalence": "not_assessed",
    }
