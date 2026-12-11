"""Small SQLite-backed customer claim intake and officer registration flow."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from knowledge_hub.data.claims_data import PROJECT_ROOT, get_policy, load_json


INTAKE_DB = PROJECT_ROOT / "data" / "knowledgehub_intake.sqlite"

# Keep the sample intake checklist small; officers make the actual completeness call.
EVIDENCE_OPTIONS = {
    "policy_schedule": "Policy schedule",
    "damage_photos": "Damage photos",
    "police_report": "Police/incident report",
    "fire_authority_report": "Fire authority report",
    "inspection_findings": "Inspection findings",
    "keys_information": "Keys information",
}


@contextmanager
def _connection() -> Iterator[sqlite3.Connection]:
    """Open the local intake database and create its one table when needed."""
    Path(INTAKE_DB).parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(INTAKE_DB, timeout=5)
    connection.row_factory = sqlite3.Row
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS claim_submissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            policy_number TEXT NOT NULL,
            incident_date TEXT NOT NULL,
            vehicle_type TEXT NOT NULL,
            damage_type TEXT NOT NULL,
            severity TEXT NOT NULL,
            description TEXT NOT NULL,
            claimed_amount REAL NOT NULL,
            evidence_present TEXT NOT NULL,
            evidence_missing TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'submitted',
            officer_note TEXT,
            claim_id TEXT UNIQUE,
            customer_id TEXT NOT NULL DEFAULT 'unassigned'
        )
        """
    )
    columns = {
        row["name"]
        for row in connection.execute("PRAGMA table_info(claim_submissions)").fetchall()
    }
    if "customer_id" not in columns:
        connection.execute(
            "ALTER TABLE claim_submissions ADD COLUMN customer_id TEXT NOT NULL DEFAULT 'unassigned'"
        )
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _from_row(row: sqlite3.Row) -> dict[str, Any]:
    """Convert one SQLite row into a plain dict for Streamlit and graph state."""
    item = dict(row)
    item["evidence_present"] = json.loads(item["evidence_present"])
    item["evidence_missing"] = json.loads(item["evidence_missing"])
    return item


def submit_claim(
    policy_number: str,
    incident_date: str,
    vehicle_type: str,
    damage_type: str,
    severity: str,
    description: str,
    claimed_amount: float,
    evidence_present: list[str],
    submission_id: int | None = None,
    customer_id: str = "customer-1001",
) -> dict[str, Any]:
    """Validate a new request or resubmission after an officer requested details."""
    policy_numbers = {item["policy_number"] for item in load_json("structured_data/policies.json")}
    rate_card = load_json("structured_data/rate_card.json")
    if policy_number not in policy_numbers or get_policy(policy_number) is None:
        raise ValueError("Select a valid sample policy.")
    if vehicle_type not in rate_card["labour_rate_per_hour"]:
        raise ValueError("Select a valid vehicle type.")
    if damage_type not in rate_card["damage_types"]:
        raise ValueError("Select a valid damage type.")
    if severity not in rate_card["severity_multiplier"]:
        raise ValueError("Select a valid severity.")
    try:
        incident = date.fromisoformat(incident_date)
    except ValueError as error:
        raise ValueError("Incident date must be a valid date.") from error
    if incident > date.today():
        raise ValueError("Incident date cannot be in the future.")
    words = description.strip().split()
    if not 20 <= len(description.strip()) <= 1000 or len(words) < 3:
        raise ValueError(
            "Describe what happened in at least 20 characters and three words."
        )
    if claimed_amount < 0:
        raise ValueError("Claimed amount cannot be negative.")
    if not set(evidence_present).issubset(EVIDENCE_OPTIONS):
        raise ValueError("The evidence checklist contains an unsupported item.")

    present = ["incident_description", *sorted(set(evidence_present))]
    required = {"policy_schedule", "damage_photos"}
    if damage_type == "theft":
        required.update({"police_report", "keys_information"})
    if damage_type == "fire_damage":
        required.update({"fire_authority_report", "inspection_findings"})
    missing = sorted(required - set(evidence_present))

    with _connection() as connection:
        values = (
            policy_number, incident.isoformat(), vehicle_type, damage_type,
            severity, description.strip(), float(claimed_amount),
            json.dumps(present), json.dumps(missing),
        )
        if submission_id is not None:
            cursor = connection.execute(
                """
                UPDATE claim_submissions
                SET policy_number = ?, incident_date = ?, vehicle_type = ?,
                    damage_type = ?, severity = ?, description = ?,
                    claimed_amount = ?, evidence_present = ?, evidence_missing = ?,
                    status = 'submitted', officer_note = NULL, customer_id = ?
                WHERE id = ? AND status = 'needs_information' AND customer_id = ?
                """,
                (*values, customer_id, submission_id, customer_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("That request is not waiting for customer information.")
        else:
            cursor = connection.execute(
                """
                INSERT INTO claim_submissions (
                    created_at, policy_number, incident_date, vehicle_type,
                    damage_type, severity, description, claimed_amount,
                    evidence_present, evidence_missing, customer_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (datetime.now(timezone.utc).isoformat(), *values, customer_id),
            )
            submission_id = cursor.lastrowid
        row = connection.execute(
            "SELECT * FROM claim_submissions WHERE id = ?", (submission_id,)
        ).fetchone()
    return _from_row(row)


def list_submissions(
    status: str | None = None, customer_id: str | None = None
) -> list[dict[str, Any]]:
    """List intake requests for the local officer queue."""
    with _connection() as connection:
        if status and customer_id:
            rows = connection.execute(
                "SELECT * FROM claim_submissions WHERE status = ? AND customer_id = ? ORDER BY id DESC",
                (status, customer_id),
            ).fetchall()
        elif status:
            rows = connection.execute(
                "SELECT * FROM claim_submissions WHERE status = ? ORDER BY id DESC",
                (status,),
            ).fetchall()
        elif customer_id:
            rows = connection.execute(
                "SELECT * FROM claim_submissions WHERE customer_id = ? ORDER BY id DESC",
                (customer_id,),
            ).fetchall()
        else:
            rows = connection.execute(
                "SELECT * FROM claim_submissions ORDER BY id DESC"
            ).fetchall()
    return [_from_row(row) for row in rows]


def update_submission_status(
    submission_id: int, status: str, officer_note: str
) -> dict[str, Any]:
    """Record an officer's manual hold/request-for-information decision."""
    if status != "needs_information" or len(officer_note.strip()) < 5:
        raise ValueError("A note of at least five characters is required.")
    with _connection() as connection:
        cursor = connection.execute(
            """
            UPDATE claim_submissions
            SET status = ?, officer_note = ?
            WHERE id = ? AND status = 'submitted'
            """,
            (status, officer_note.strip(), submission_id),
        )
        if cursor.rowcount != 1:
            raise ValueError("This submission is no longer waiting for officer review.")
        row = connection.execute(
            "SELECT * FROM claim_submissions WHERE id = ?", (submission_id,)
        ).fetchone()
    return _from_row(row)


def _submission_as_claim(submission: dict[str, Any]) -> dict[str, Any]:
    """Adapt an officer-registered submission to the existing assessment schema."""
    return {
        "claim_id": submission["claim_id"],
        "policy_number": submission["policy_number"],
        "incident_date": submission["incident_date"],
        "claim_status": "registered",
        "vehicle_type": submission["vehicle_type"],
        "damage_type": submission["damage_type"],
        "severity": submission["severity"],
        "reported_description": submission["description"],
        "claimed_amount": submission["claimed_amount"],
        "assigned_team": "motor_assessment",
        "evidence_present": submission["evidence_present"],
        "evidence_missing": submission["evidence_missing"],
        "record_source": "registered_claims",
        "customer_id": submission["customer_id"],
    }


def register_submission(submission_id: int, officer_note: str) -> dict[str, Any]:
    """Register a manually checked submission so the existing review graph can run."""
    if len(officer_note.strip()) < 5:
        raise ValueError("Add a short officer note before registration.")
    seed_claims = load_json("structured_data/claims.json")
    with _connection() as connection:
        row = connection.execute(
            "SELECT * FROM claim_submissions WHERE id = ?", (submission_id,)
        ).fetchone()
        if row is None or row["status"] != "submitted":
            raise ValueError("This submission is no longer waiting for officer review.")
        missing = json.loads(row["evidence_missing"])
        if missing:
            labels = ", ".join(EVIDENCE_OPTIONS.get(item, item) for item in missing)
            raise ValueError(
                f"Cannot register yet: required evidence is missing ({labels}). "
                "Hold the request and ask the customer to provide it."
            )
        registered_ids = connection.execute(
            "SELECT claim_id FROM claim_submissions WHERE claim_id IS NOT NULL"
        ).fetchall()
        used_numbers = [
            int(claim["claim_id"].split("-")[1])
            for claim in seed_claims
        ] + [
            int(item["claim_id"].split("-")[1])
            for item in registered_ids
        ]
        claim_id = f"CLM-{max(used_numbers, default=1000) + 1:04d}"
        connection.execute(
            """
            UPDATE claim_submissions
            SET status = 'registered', officer_note = ?, claim_id = ?
            WHERE id = ? AND status = 'submitted'
            """,
            (officer_note.strip(), claim_id, submission_id),
        )
        registered = connection.execute(
            "SELECT * FROM claim_submissions WHERE id = ?", (submission_id,)
        ).fetchone()
    return _submission_as_claim(_from_row(registered))


def list_registered_claims(customer_id: str | None = None) -> list[dict[str, Any]]:
    """Return claims registered by officers, adapted for existing claim screens."""
    with _connection() as connection:
        if customer_id:
            rows = connection.execute(
                "SELECT * FROM claim_submissions WHERE status = 'registered' AND customer_id = ? ORDER BY id",
                (customer_id,),
            ).fetchall()
        else:
            rows = connection.execute(
                "SELECT * FROM claim_submissions WHERE status = 'registered' ORDER BY id"
            ).fetchall()
    return [_submission_as_claim(_from_row(row)) for row in rows]


def get_registered_claim(
    claim_id: str, customer_id: str | None = None
) -> dict[str, Any] | None:
    """Look up one officer-registered claim for the existing assessment graph."""
    with _connection() as connection:
        if customer_id:
            row = connection.execute(
                "SELECT * FROM claim_submissions WHERE claim_id = ? AND status = 'registered' AND customer_id = ?",
                (claim_id, customer_id),
            ).fetchone()
        else:
            row = connection.execute(
                "SELECT * FROM claim_submissions WHERE claim_id = ? AND status = 'registered'",
                (claim_id,),
            ).fetchone()
    return _submission_as_claim(_from_row(row)) if row else None


def registered_policy_numbers(customer_id: str) -> list[str]:
    """Return policy numbers attached only to claims owned by this demo user."""
    with _connection() as connection:
        rows = connection.execute(
            """
            SELECT DISTINCT policy_number FROM claim_submissions
            WHERE status = 'registered' AND customer_id = ?
            ORDER BY policy_number
            """,
            (customer_id,),
        ).fetchall()
    return [row["policy_number"] for row in rows]
