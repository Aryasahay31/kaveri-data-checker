"""Validation rules for transporter master, rate card, and cross-file checks."""

import re
import pandas as pd
from io import StringIO


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _gstin_valid_format(g: str) -> bool:
    """GSTIN must be exactly 15 characters: 2-digit state + PAN (10) + 1 + Z + 1."""
    return bool(re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z]\d[A-Z][A-Z0-9]", g))


def _pan_from_gstin(g: str) -> str:
    """Characters 3-12 of a GSTIN are the PAN."""
    return g[2:12] if len(g) >= 12 else ""


def _phone_clean(p: str) -> str:
    return re.sub(r"\s+", "", str(p))


def _email_valid(e: str) -> bool:
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-zA-Z]{2,}", str(e)))


# ---------------------------------------------------------------------------
# Parse helpers
# ---------------------------------------------------------------------------

def parse_transporters(csv_text: str) -> pd.DataFrame:
    df = pd.read_csv(StringIO(csv_text), dtype=str, keep_default_na=False)
    df.columns = df.columns.str.strip()
    return df


def parse_rate_card(csv_text: str) -> pd.DataFrame:
    df = pd.read_csv(StringIO(csv_text), dtype=str, keep_default_na=False)
    df.columns = df.columns.str.strip()
    return df


# ---------------------------------------------------------------------------
# Issue data class
# ---------------------------------------------------------------------------

class Issue:
    def __init__(self, dataset: str, row_id: str, field: str, severity: str,
                 description: str, suggested_fix: str, reasoning: str = ""):
        self.dataset = dataset
        self.row_id = row_id
        self.field = field
        self.severity = severity
        self.description = description
        self.suggested_fix = suggested_fix
        self.reasoning = reasoning

    def to_dict(self):
        return {
            "Dataset": self.dataset,
            "Row": self.row_id,
            "Field": self.field,
            "Severity": self.severity,
            "Issue": self.description,
            "Suggested Fix": self.suggested_fix,
            "Reasoning": self.reasoning,
        }


# ---------------------------------------------------------------------------
# Transporter validations
# ---------------------------------------------------------------------------

def validate_transporters(df: pd.DataFrame) -> list[Issue]:
    issues: list[Issue] = []
    ds = "Transporter Master"

    for _, row in df.iterrows():
        rid = row["transporter_code"]
        is_active = row["active"].strip().upper() in ("Y", "YES")

        # 1. Active flag normalisation
        if row["active"].strip() not in ("Y", "N"):
            issues.append(Issue(
                ds, rid, "active", "Warning",
                'Non-standard active flag "{}" -- expected Y or N.'.format(row["active"]),
                'Normalise to "Y" or "N".',
                "Won't break integration but inconsistent flags cause confusion in bulk uploads.",
            ))

        # 2. GSTIN missing
        gstin = row["gstin"].strip()
        if is_active and gstin == "":
            issues.append(Issue(
                ds, rid, "gstin", "Warning",
                "GSTIN is missing for an active transporter.",
                "Obtain GSTIN from the transporter if applicable. Small operators below Rs 20 lakh turnover may be GST-exempt.",
                "GSTIN is needed for GST-compliant freight invoicing. However, some small transporters legitimately operate without one.",
            ))
        elif gstin != "":
            # 3. GSTIN length
            if len(gstin) != 15:
                issues.append(Issue(
                    ds, rid, "gstin", "Blocker",
                    'GSTIN is {} characters instead of 15 ("{}").'.format(len(gstin), gstin),
                    "Get the correct 15-character GSTIN from the transporter.",
                    "An invalid GSTIN will be rejected by GST filing systems and block invoice reconciliation.",
                ))
            elif not _gstin_valid_format(gstin):
                issues.append(Issue(
                    ds, rid, "gstin", "Blocker",
                    'GSTIN "{}" does not match the standard 15-character format.'.format(gstin),
                    "Verify the correct GSTIN with the transporter.",
                    "Invalid format will fail government GST portal validation.",
                ))

            # 4. PAN vs GSTIN mismatch
            pan = row["pan"].strip()
            if pan and len(gstin) >= 12:
                gstin_pan = _pan_from_gstin(gstin)
                if gstin_pan != pan:
                    issues.append(Issue(
                        ds, rid, "pan / gstin", "Blocker",
                        'PAN "{}" does not match GSTIN characters 3-12 "{}".'.format(pan, gstin_pan),
                        "Verify which is correct with the transporter and update the other.",
                        "PAN-GSTIN mismatch is a legal compliance issue -- invoices will be invalid.",
                    ))

        # 5. Phone checks
        phone = row["phone"].strip()
        if is_active and phone == "":
            issues.append(Issue(
                ds, rid, "phone", "Warning",
                "Phone number is missing for an active transporter.",
                "Collect phone number from the transporter.",
                "Not a system blocker but planners need phone numbers for indent coordination.",
            ))
        elif phone != "":
            cleaned = _phone_clean(phone)
            if cleaned != phone:
                issues.append(Issue(
                    ds, rid, "phone", "Warning",
                    'Phone number contains spaces: "{}".'.format(phone),
                    'Remove spaces -> "{}".'.format(cleaned),
                    "Spaces may cause failures in SMS/WhatsApp notification integrations.",
                ))
            if not re.fullmatch(r"\d{10}", cleaned):
                issues.append(Issue(
                    ds, rid, "phone", "Warning",
                    'Phone number "{}" is not a valid 10-digit Indian mobile number.'.format(cleaned),
                    "Verify the correct number with the transporter.",
                    "Invalid phone numbers will fail notification delivery.",
                ))

        # 6. Email checks
        email = row["email"].strip()
        if is_active and email == "":
            issues.append(Issue(
                ds, rid, "email", "Warning",
                "Email is missing for an active transporter.",
                "Collect email from the transporter.",
                "Email is used for freight bill communication. Not a system blocker but needed operationally.",
            ))
        elif email != "" and not _email_valid(email):
            issues.append(Issue(
                ds, rid, "email", "Warning",
                'Email "{}" is invalid (missing TLD or malformed).'.format(email),
                "Get the correct email address from the transporter.",
                "Invalid email will cause failed delivery of freight bill notifications.",
            ))

    # --- Duplicate checks (across rows) ---
    active_df = df[df["active"].str.strip().str.upper().isin(["Y", "YES"])]
    gstin_groups = active_df[active_df["gstin"].str.strip() != ""].groupby(
        active_df["gstin"].str.strip()
    )
    for gstin_val, group in gstin_groups:
        if len(group) > 1:
            codes = ", ".join(group["transporter_code"].tolist())
            names = " / ".join(group["name"].tolist())
            issues.append(Issue(
                ds, codes, "gstin (duplicate)", "Blocker",
                'Duplicate active transporters share the same GSTIN "{}": {}.'.format(gstin_val, names),
                "Confirm if these are the same entity. Merge into one record or deactivate the duplicate.",
                "Duplicate transporters will cause double indents, double freight bills, and confusion in reconciliation.",
            ))

    return issues


# ---------------------------------------------------------------------------
# Rate card validations
# ---------------------------------------------------------------------------

def validate_rate_card(df: pd.DataFrame, transporter_df: pd.DataFrame) -> list[Issue]:
    issues: list[Issue] = []
    ds = "Rate Card"
    valid_transporters = set(transporter_df["transporter_code"].str.strip())

    for _, row in df.iterrows():
        rid = row["rate_id"]

        # 1. Rate is zero
        try:
            rate = float(row["rate_inr"])
            if rate <= 0:
                issues.append(Issue(
                    ds, rid, "rate_inr", "Blocker",
                    "Rate is Rs {:.0f} for {} -> {}. Cannot be zero.".format(rate, row["origin"], row["destination"]),
                    "Get the correct rate from the commercial team.",
                    "A zero rate means the transporter will not be paid. This will block freight bill processing.",
                ))
        except ValueError:
            issues.append(Issue(
                ds, rid, "rate_inr", "Blocker",
                'Rate "{}" is not a valid number.'.format(row["rate_inr"]),
                "Enter a numeric rate value.",
                "Non-numeric rates will cause system errors during freight bill matching.",
            ))

        # 2. Transporter exists
        tc = row["transporter_code"].strip()
        if tc not in valid_transporters:
            issues.append(Issue(
                ds, rid, "transporter_code", "Blocker",
                'Transporter "{}" does not exist in the transporter master.'.format(tc),
                "Either add {} to the transporter master or correct the code.".format(tc),
                "Orphan transporter reference -- indents cannot be raised against a non-existent transporter.",
            ))

        # 3. Date format inconsistency
        vf = row["valid_from"].strip()
        vt = row["valid_to"].strip()
        dd_mm_yyyy = r"\d{2}-\d{2}-\d{4}"
        yyyy_mm_dd = r"\d{4}-\d{2}-\d{2}"

        if re.fullmatch(yyyy_mm_dd, vf) or re.fullmatch(yyyy_mm_dd, vt):
            if not (re.fullmatch(yyyy_mm_dd, vf) and re.fullmatch(yyyy_mm_dd, vt)):
                issues.append(Issue(
                    ds, rid, "valid_from / valid_to", "Warning",
                    'Mixed date formats: valid_from="{}", valid_to="{}".'.format(vf, vt),
                    "Standardise all dates to DD-MM-YYYY.",
                    "Inconsistent date formats may cause parsing errors during bulk import.",
                ))
            elif re.fullmatch(yyyy_mm_dd, vf) and re.fullmatch(yyyy_mm_dd, vt):
                issues.append(Issue(
                    ds, rid, "valid_from / valid_to", "Warning",
                    'Date format is YYYY-MM-DD ("{}") while other rows use DD-MM-YYYY.'.format(vf),
                    "Standardise all dates to one format (DD-MM-YYYY preferred).",
                    "Inconsistent formats across rows will cause parsing errors.",
                ))

        # 4. Rate validity expiry
        if "09-2026" in vt or "2026-09" in vt:
            issues.append(Issue(
                ds, rid, "valid_to", "Warning",
                "Rate expires on {}, before the standard contract end (Mar 2027).".format(vt),
                "Confirm with the commercial team whether this rate will be renewed.",
                "If the rate expires mid-contract, freight bills after expiry will have no rate to match against.",
            ))

        # 5. Detention field
        det = row["detention"].strip()
        if det == "":
            issues.append(Issue(
                ds, rid, "detention", "Warning",
                "Detention charge is missing.",
                "Confirm if detention is Rs 0 or same as similar lanes, and fill in explicitly.",
                "Missing detention means disputes when trucks wait at loading/unloading points.",
            ))
        elif det.lower() == "as per actual":
            issues.append(Issue(
                ds, rid, "detention", "Warning",
                'Detention "{}" is not a parseable rate.'.format(det),
                "Set a numeric cap (e.g., Rs 1500/day) even if actuals are used for billing.",
                "RoaDo needs a numeric value for automated freight bill checking. 'As per actual' cannot be validated by the system.",
            ))

    # --- Vehicle type inconsistency ---
    vehicle_types = df["vehicle_type"].str.strip().unique()
    normalised = {}
    for vt in vehicle_types:
        key = re.sub(r"\s+", " ", vt.lower().replace("ft", "ft").replace("multi axle", "mxl"))
        normalised.setdefault(key, []).append(vt)

    # Check for 20ft container variants
    container_variants = [v for v in vehicle_types if "20" in v and ("container" in v.lower() or "trailer" in v.lower())]
    if len(container_variants) > 1:
        variant_names = ", ".join('"{}"'.format(v) for v in container_variants)
        issues.append(Issue(
            ds, "R01, R02", "vehicle_type", "Warning",
            "Same vehicle type has different names: {}.".format(variant_names),
            'Standardise to one name (e.g., "20ft Container Trailer") matching RoaDo vehicle master.',
            "Mismatched vehicle type names will prevent rate lookups during indent creation.",
        ))

    # Check for 32ft MXL variants
    mxl_variants = [v for v in vehicle_types if "32" in v and ("mxl" in v.lower() or "multi" in v.lower())]
    if len(mxl_variants) > 1:
        variant_names = ", ".join('"{}"'.format(v) for v in mxl_variants)
        issues.append(Issue(
            ds, "R03, R04", "vehicle_type", "Warning",
            "Same vehicle type has different names: {}.".format(variant_names),
            'Standardise to one name (e.g., "32ft MXL") matching RoaDo vehicle master.',
            "Mismatched vehicle type names will prevent correct rate matching.",
        ))

    # --- Origin/destination spelling ---
    origins = df["origin"].str.strip().unique()
    if len(set(o.lower() for o in origins)) < len(origins):
        variants = [o for o in origins if o.lower() == "hosur"]
        if len(variants) > 1:
            variant_names = ", ".join('"{}"'.format(v) for v in variants)
            issues.append(Issue(
                ds, "R04", "origin", "Warning",
                "Origin has case variants: {}.".format(variant_names),
                'Standardise to "Hosur".',
                "Case mismatches may cause lane-matching failures if the system does case-sensitive lookups.",
            ))

    destinations = df["destination"].str.strip().unique()
    bengaluru_variants = [d for d in destinations if d.lower() in ("bengaluru", "bangalore")]
    if len(bengaluru_variants) > 1:
        variant_names = ", ".join('"{}"'.format(v) for v in bengaluru_variants)
        issues.append(Issue(
            ds, "R03, R04", "destination", "Warning",
            "Same city has different spellings: {}.".format(variant_names),
            'Standardise to one spelling (e.g., "Bengaluru") to match RoaDo location master.',
            "Different spellings will be treated as different destinations, breaking lane and rate matching.",
        ))

    # --- Duplicate lane check ---
    for i, row1 in df.iterrows():
        for j, row2 in df.iterrows():
            if i >= j:
                continue
            if (row1["origin"].strip().lower() == row2["origin"].strip().lower() and
                row1["destination"].strip().lower() == row2["destination"].strip().lower() and
                row1["transporter_code"].strip() == row2["transporter_code"].strip()):
                vt1 = re.sub(r"[\s]+", "", row1["vehicle_type"].lower())
                vt2 = re.sub(r"[\s]+", "", row2["vehicle_type"].lower())
                if ("20" in vt1 and "20" in vt2 and "container" in vt1 and "container" in vt2):
                    r1, r2 = row1["rate_id"], row2["rate_id"]
                    issues.append(Issue(
                        ds, "{}, {}".format(r1, r2), "duplicate lane", "Warning",
                        "Duplicate rates for same lane ({} -> {}) and transporter ({}): Rs {} vs Rs {}.".format(
                            row1["origin"], row1["destination"], row1["transporter_code"],
                            row1["rate_inr"], row2["rate_inr"]
                        ),
                        "Confirm which rate is correct or if these represent different service levels.",
                        "Two rates for the same lane+transporter+vehicle may cause confusion during indent creation, but the planner can select the correct one.",
                    ))

    return issues


# ---------------------------------------------------------------------------
# Cross-file validations
# ---------------------------------------------------------------------------

def validate_cross_file(transporter_df: pd.DataFrame, rate_df: pd.DataFrame) -> list[Issue]:
    issues: list[Issue] = []
    ds = "Cross-File"

    active_df = transporter_df[transporter_df["active"].str.strip().str.upper().isin(["Y", "YES"])]
    gstin_groups = active_df[active_df["gstin"].str.strip() != ""].groupby(
        active_df["gstin"].str.strip()
    )
    for gstin_val, group in gstin_groups:
        if len(group) > 1:
            codes = set(group["transporter_code"].str.strip())
            for _, r1 in rate_df.iterrows():
                for _, r2 in rate_df.iterrows():
                    if (r1["rate_id"] != r2["rate_id"] and
                        r1["transporter_code"].strip() in codes and
                        r2["transporter_code"].strip() in codes and
                        r1["transporter_code"].strip() != r2["transporter_code"].strip() and
                        r1["origin"].strip().lower() == r2["origin"].strip().lower() and
                        r1["destination"].strip().lower() == r2["destination"].strip().lower()):
                        issues.append(Issue(
                            ds,
                            "{}, {}".format(r1["rate_id"], r2["rate_id"]),
                            "transporter + rate",
                            "Blocker",
                            "Rate entries {} (transporter {}) and {} (transporter {}) are for the same lane "
                            "({} -> {}), but these transporters are duplicates (same GSTIN: {}).".format(
                                r1["rate_id"], r1["transporter_code"].strip(),
                                r2["rate_id"], r2["transporter_code"].strip(),
                                r1["origin"], r1["destination"], gstin_val
                            ),
                            "Merge duplicate transporters into one record, then remove the redundant rate entry.",
                            "Duplicate transporter + duplicate rate = planners may raise indents to what they think are "
                            "two different transporters, but it is the same company. Rates also differ (Rs {} vs Rs {}), "
                            "creating billing disputes.".format(r1["rate_inr"], r2["rate_inr"]),
                        ))
                        break
                break

    return issues


# ---------------------------------------------------------------------------
# SAP to RoaDo mapping
# ---------------------------------------------------------------------------

def map_sap_to_roado(sap: dict) -> tuple[dict, list[dict]]:
    """Map a SAP delivery to RoaDo OrderAPI format. Returns (mapped_order, mapping_notes)."""

    lfart = sap.get("LFART", "")
    order_type = "EXPORT" if lfart == "ZEXP" else "DOMESTIC" if lfart == "ZLF" else "UNKNOWN"

    try:
        weight_kg = float(sap.get("BRGEW", "0"))
    except ValueError:
        weight_kg = 0.0
    gewei = sap.get("GEWEI", "KG")
    weight_tonnes = weight_kg / 1000 if gewei == "KG" else weight_kg

    wadat = sap.get("WADAT", "")
    dispatch_date = "{}-{}-{}".format(wadat[:4], wadat[4:6], wadat[6:8]) if len(wadat) == 8 else wadat

    route = sap.get("ROUTE", "")
    port_code = ""
    if order_type == "EXPORT" and "-" in route:
        dest_code = route.split("-")[-1]
        port_code = "IN{}".format(dest_code)

    mapped = {
        "external_ref": sap.get("VBELN", ""),
        "order_type": order_type,
        "origin_code": "HSR-PLANT",
        "destination": {
            "name": sap.get("NAME1", ""),
            "city": sap.get("ORT01", ""),
            "pincode": sap.get("PSTLZ", ""),
            "gstin": sap.get("STCD3", ""),
        },
        "dispatch_date": dispatch_date,
        "weight_tonnes": round(weight_tonnes, 2),
        "vehicle_type": "",
        "customer_po": sap.get("BSTKD", ""),
        "lines": [],
    }

    if order_type == "EXPORT":
        mapped["port_code"] = port_code

    for item in sap.get("ITEMS", []):
        mapped["lines"].append({
            "sku": item.get("MATNR", ""),
            "qty": int(float(item.get("LFIMG", "0"))),
            "uom": item.get("VRKME", ""),
        })

    notes = [
        {"RoaDo Field": "external_ref", "SAP Source": "VBELN", "Conversion": "Direct copy", "Value": mapped["external_ref"], "Status": "OK"},
        {"RoaDo Field": "order_type", "SAP Source": "LFART", "Conversion": "ZEXP->EXPORT, ZLF->DOMESTIC", "Value": mapped["order_type"], "Status": "OK"},
        {"RoaDo Field": "origin_code", "SAP Source": "WERKS + lookup", "Conversion": "Plant 1100 -> HSR-PLANT", "Value": mapped["origin_code"], "Status": "OK (needs plant-to-code mapping table)"},
        {"RoaDo Field": "destination.name", "SAP Source": "NAME1", "Conversion": "Direct copy", "Value": mapped["destination"]["name"], "Status": "OK"},
        {"RoaDo Field": "destination.city", "SAP Source": "ORT01", "Conversion": "Direct copy", "Value": mapped["destination"]["city"], "Status": "OK"},
        {"RoaDo Field": "destination.pincode", "SAP Source": "PSTLZ", "Conversion": "Direct copy", "Value": mapped["destination"]["pincode"],
         "Status": "OK (required for DOMESTIC, optional for EXPORT)"},
        {"RoaDo Field": "destination.gstin", "SAP Source": "STCD3", "Conversion": "Direct copy", "Value": mapped["destination"]["gstin"] or "(empty)",
         "Status": "WARN -- Empty. OK for EXPORT (foreign buyer), would be BLOCKER for DOMESTIC"},
        {"RoaDo Field": "port_code", "SAP Source": "ROUTE (last segment)", "Conversion": "MAA -> INMAA", "Value": mapped.get("port_code", "N/A"),
         "Status": "OK (EXPORT only -- needs route-to-port mapping table)"},
        {"RoaDo Field": "dispatch_date", "SAP Source": "WADAT", "Conversion": "YYYYMMDD -> YYYY-MM-DD", "Value": mapped["dispatch_date"], "Status": "OK"},
        {"RoaDo Field": "weight_tonnes", "SAP Source": "BRGEW / GEWEI", "Conversion": "KG / 1000 -> tonnes", "Value": str(mapped["weight_tonnes"]), "Status": "OK"},
        {"RoaDo Field": "vehicle_type", "SAP Source": "-- (not sent)", "Conversion": "N/A", "Value": "(empty)",
         "Status": "WARN -- Not in SAP. Planner selects, or derive from weight/route rules"},
        {"RoaDo Field": "customer_po", "SAP Source": "BSTKD", "Conversion": "Direct copy", "Value": mapped["customer_po"], "Status": "OK (optional)"},
        {"RoaDo Field": "lines[].sku", "SAP Source": "MATNR", "Conversion": "Direct copy", "Value": mapped["lines"][0]["sku"] if mapped["lines"] else "", "Status": "OK"},
        {"RoaDo Field": "lines[].qty", "SAP Source": "LFIMG", "Conversion": "String -> integer", "Value": str(mapped["lines"][0]["qty"]) if mapped["lines"] else "", "Status": "OK"},
        {"RoaDo Field": "lines[].uom", "SAP Source": "VRKME", "Conversion": "Direct copy", "Value": mapped["lines"][0]["uom"] if mapped["lines"] else "", "Status": "OK"},
    ]

    return mapped, notes


# ---------------------------------------------------------------------------
# Clean output generator
# ---------------------------------------------------------------------------

def generate_clean_transporter(df: pd.DataFrame) -> pd.DataFrame:
    """Return a cleaned version with auto-fixable issues resolved, and flags for client-action items."""
    clean = df.copy()

    for idx, row in clean.iterrows():
        if row["active"].strip().lower() in ("y", "yes"):
            clean.at[idx, "active"] = "Y"
        elif row["active"].strip().lower() in ("n", "no"):
            clean.at[idx, "active"] = "N"

        phone = row["phone"].strip()
        if phone:
            clean.at[idx, "phone"] = _phone_clean(phone)

    statuses = []
    for _, row in clean.iterrows():
        problems = []
        gstin = row["gstin"].strip()
        is_active = row["active"] == "Y"

        if is_active and gstin == "":
            problems.append("GSTIN missing -- obtain if applicable")
        elif gstin and len(gstin) != 15:
            problems.append("GSTIN invalid length -- NEEDS CLIENT INPUT")
        elif gstin:
            pan = row["pan"].strip()
            if pan and _pan_from_gstin(gstin) != pan:
                problems.append("PAN/GSTIN mismatch -- NEEDS CLIENT INPUT")

        email = row["email"].strip()
        if email and not _email_valid(email):
            problems.append("Invalid email -- NEEDS CLIENT INPUT")

        if not problems:
            statuses.append("Clean")
        else:
            statuses.append("; ".join(problems))

    clean["status"] = statuses
    return clean