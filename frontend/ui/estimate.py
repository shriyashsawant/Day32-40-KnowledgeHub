"""Display the same saved cost breakdown to officers and reviewers."""

import streamlit as st

RATE_CARD_URL = (
    "https://github.com/shriyashsawant/Day32-40-KnowledgeHub/blob/main/"
    "data/KnowledgeHub_Synthetic_Data_Pack/structured_data/rate_card.json"
)


def show_estimate(estimate):
    """Use the amounts from the calculator, including allowances and tax."""
    currency = estimate["currency"]
    items = estimate["line_items"]
    labour = estimate["labour"]
    tax = estimate["tax"]
    # Older paused assessments saved the amounts without their base rates.
    subtotal = estimate.get("subtotal")
    if subtotal is None:
        subtotal = round(sum(item["amount"] for item in items) + labour, 2)

    rows = [f"| Charge | Calculation | Amount ({currency}) |", "|:---|:---|---:|"]
    multiplier = estimate.get("severity_multiplier")
    for item in items:
        name = item["item"].replace("_", " ").capitalize()
        formula = "—"
        if multiplier is not None and "base_amount" in item:
            formula = f"{item['base_amount']:,.2f} × {multiplier:g}"
        rows.append(f"| {name} | {formula} | {item['amount']:,.2f} |")

    labour_formula = tax_formula = "—"
    if multiplier is not None:
        st.caption(f"{estimate['severity'].capitalize()} severity · {multiplier:g}× on items and labour")
        labour_formula = f"{estimate['labour_hours']:g} h × {estimate['hourly_rate']:,.2f} × {multiplier:g}"
        tax_formula = f"{subtotal:,.2f} × {estimate['tax_rate']:.0%}"
    rows.extend([
        f"| Labour | {labour_formula} | {labour:,.2f} |",
        f"| Subtotal | Before tax | {subtotal:,.2f} |",
        f"| Tax | {tax_formula} | {tax:,.2f} |",
        f"| **Total** | **Including tax** | **{estimate['total']:,.2f}** |",
    ])
    st.markdown("\n".join(rows))
    st.markdown(f"Source · [rate_card.json · {estimate['rate_card_id']}]({RATE_CARD_URL})")
    if estimate.get("damage_type"):
        st.caption(f"Rate card entry · {estimate['damage_type']} · {estimate['vehicle_type']}")
    st.caption("Indicative estimate for training. A reviewer decides whether the claim proceeds.")
