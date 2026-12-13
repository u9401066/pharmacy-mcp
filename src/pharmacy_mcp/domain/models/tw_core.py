"""TW Core IG 1.0.0 medication identifiers. No inference from display text."""

import re
from typing import Any

ROOT = "https://twcore.mohw.gov.tw/ig/twcore"
SYSTEMS = {
    "fda": f"{ROOT}/CodeSystem/medication-fda-tw",
    "nhi": f"{ROOT}/CodeSystem/medication-nhi-tw",
}
PATIENT_TYPES = frozenset(
    {"MedicationRequest", "MedicationDispense", "MedicationStatement"}
)


def valid_code(system: str, code: str) -> bool:
    pattern = {"nhi": r"[A-Z0-9]{10}", "fda": r"[\u4e00-\u9fff]+字第[0-9]{6}號"}.get(
        system
    )
    return bool(pattern and re.fullmatch(pattern, code))


def project(
    resource: dict[str, Any], kind: str, expected: tuple[str, str] | None
) -> dict[str, Any]:
    """Generate local-only lookup candidates. Do not return subject or narrative."""
    if (
        resource.get("modifierExtension")
        or resource.get("status") == "entered-in-error"
    ):
        raise ValueError("Unsupported modifier or invalid record")
    if kind == "Medication":
        concept = resource.get("code")
    else:
        concept = resource.get("medicationCodeableConcept")
        if "medicationReference" in resource:
            if concept is not None:
                raise ValueError("Ambiguous medication choice")
            ref = resource["medicationReference"]["reference"]
            if not isinstance(ref, str) or not ref.startswith("#") or len(ref) < 2:
                return {"resolution": "unresolved_reference", "lookups": []}
            contained = [
                r for r in resource.get("contained", []) if r.get("id") == ref[1:]
            ]
            if len(contained) != 1 or contained[0].get("resourceType") != "Medication":
                return {"resolution": "unresolved_reference", "lookups": []}
            return project(contained[0], "Medication", None)
    identifiers: dict[str, str] = {}
    if not isinstance(concept, dict) or not isinstance(concept.get("coding", []), list):
        raise ValueError("Missing code concept")
    for coding in concept.get("coding", []):
        for key, uri in SYSTEMS.items():
            if coding.get("system") != uri:
                continue
            code = coding.get("code")
            if not isinstance(code, str) or not valid_code(key, code):
                raise ValueError("Invalid product identifier")
            if key in identifiers and identifiers[key] != code:
                raise ValueError("Conflicting product identifiers")
            identifiers[key] = code
    if expected and identifiers.get(expected[0]) != expected[1]:
        raise ValueError("Unmatched product")
    return {
        "resolution": "candidate" if identifiers else "unknown_system",
        "lookups": [
            {
                "query": code,
                "sources": ["tw-profile" if key == "fda" else "tw-nhi"],
                "system": SYSTEMS[key],
                **({"context": {"nhi_exact": True}} if key == "nhi" else {}),
            }
            for key, code in sorted(identifiers.items())
        ],
    }
