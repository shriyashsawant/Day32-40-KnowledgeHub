"""Calculate parts, labour and tax from the synthetic rate card."""

from typing import Any

from knowledge_hub.data.claim_and_policy_records import load_json


def calculate_estimate(damage_type: str, vehicle_type: str, severity: str) -> dict[str, Any]:
    if not all(isinstance(value, str) and value.strip() for value in (vehicle_type, damage_type, severity)):
        return {"ok": False, "error_code": "VALIDATION_ERROR",
                "message": "Vehicle type, damage type and severity are required."}
    rate_card = load_json("structured_data/rate_card.json")
    # Accept common casing variations such as "suv" and "SUV".
    vehicles = {name.casefold(): name for name in rate_card["labour_rate_per_hour"]}
    vehicle_type = vehicles.get(vehicle_type.strip().casefold(), vehicle_type)
    severity = severity.strip().casefold()
    if (
        damage_type not in rate_card["damage_types"]
        or vehicle_type not in rate_card["labour_rate_per_hour"]
        or severity not in rate_card["severity_multiplier"]
    ):
        return {
            "ok": False,
            "error_code": "VALIDATION_ERROR",
            "message": "damage_type, vehicle_type, or severity is not in the sample rate card",
        }

    damage = rate_card["damage_types"][damage_type]
    multiplier = rate_card["severity_multiplier"][severity]
    hourly_rate = rate_card["labour_rate_per_hour"][vehicle_type]

    # Round each displayed charge before adding tax so the breakdown reconciles.
    line_items = [
        {"item": name, "base_amount": amount, "amount": round(amount * multiplier, 2)}
        for name, amount in damage["parts"].items()
    ]
    # The rate card includes diagnostic and inspection allowances among its items.
    items_total = sum(item["amount"] for item in line_items)
    labour = round(damage["labour_hours"] * hourly_rate * multiplier, 2)
    subtotal = round(items_total + labour, 2)
    tax = round(subtotal * rate_card["tax_rate"], 2)
    return {
        "ok": True,
        "rate_card_id": rate_card["rate_card_id"],
        "currency": rate_card["currency"],
        "damage_type": damage_type,
        "vehicle_type": vehicle_type,
        "severity": severity,
        "severity_multiplier": multiplier,
        "line_items": line_items,
        "labour_hours": damage["labour_hours"],
        "hourly_rate": hourly_rate,
        "subtotal": subtotal,
        "tax_rate": rate_card["tax_rate"],
        "labour": labour,
        "tax": tax,
        "total": round(subtotal + tax, 2),
        "assumptions": [rate_card["calculation_note"], f"severity multiplier: {multiplier}"],
    }
