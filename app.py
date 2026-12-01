"""Kaveri Tyres — Data Readiness Checker for RoaDo Go-Live."""

import streamlit as st
import pandas as pd
import json

from data import TRANSPORTER_CSV, RATE_CARD_CSV, SAP_SAMPLE
from validators import (
    parse_transporters,
    parse_rate_card,
    validate_transporters,
    validate_rate_card,
    validate_cross_file,
    map_sap_to_roado,
    generate_clean_transporter,
)

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Kaveri Tyres — Data Readiness Checker",
    page_icon="K",
    layout="wide",
)

st.title("Kaveri Tyres — Data Readiness Checker")
st.caption("RoaDo Go-Live Data Validation  |  Prepared by Arya Sahay")

# ---------------------------------------------------------------------------
# Load & validate
# ---------------------------------------------------------------------------
transporter_df = parse_transporters(TRANSPORTER_CSV)
rate_df = parse_rate_card(RATE_CARD_CSV)

transporter_issues = validate_transporters(transporter_df)
rate_issues = validate_rate_card(rate_df, transporter_df)
cross_issues = validate_cross_file(transporter_df, rate_df)

all_issues = transporter_issues + rate_issues + cross_issues
issues_df = pd.DataFrame([i.to_dict() for i in all_issues])

# ---------------------------------------------------------------------------
# Counts
# ---------------------------------------------------------------------------
t_blockers = sum(1 for i in transporter_issues if i.severity == "Blocker")
t_warnings = sum(1 for i in transporter_issues if i.severity == "Warning")
r_blockers = sum(1 for i in rate_issues if i.severity == "Blocker")
r_warnings = sum(1 for i in rate_issues if i.severity == "Warning")
x_blockers = sum(1 for i in cross_issues if i.severity == "Blocker")
x_warnings = sum(1 for i in cross_issues if i.severity == "Warning")
total_blockers = t_blockers + r_blockers + x_blockers
total_warnings = t_warnings + r_warnings + x_warnings

# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
st.markdown("---")

if total_blockers > 0:
    st.error(f"NOT READY FOR GO-LIVE — {total_blockers} blocking issue(s) must be resolved before go-live.")
else:
    st.success("READY FOR GO-LIVE — No blocking issues found. Warnings should be addressed but won't block launch.")

col1, col2, col3, col4 = st.columns(4)
col1.metric("Total Issues", total_blockers + total_warnings)
col2.metric("Blockers", total_blockers)
col3.metric("Warnings", total_warnings)
col4.metric("Datasets Checked", 2)

st.markdown("---")

# Summary cards
c1, c2, c3 = st.columns(3)
with c1:
    st.markdown("#### Transporter Master")
    st.markdown(f"**{len(transporter_df)} rows** — {t_blockers} blockers, {t_warnings} warnings")
    clean_t = len(transporter_df) - len(set(i.row_id for i in transporter_issues))
    st.progress(max(0, clean_t) / len(transporter_df) if len(transporter_df) > 0 else 0)
    st.caption(f"{max(0,clean_t)} of {len(transporter_df)} rows clean")

with c2:
    st.markdown("#### Rate Card")
    st.markdown(f"**{len(rate_df)} rows** — {r_blockers} blockers, {r_warnings} warnings")
    clean_r = len(rate_df) - len(set(i.row_id for i in rate_issues))
    st.progress(max(0, clean_r) / len(rate_df) if len(rate_df) > 0 else 0)
    st.caption(f"{max(0,clean_r)} of {len(rate_df)} rows clean")

with c3:
    st.markdown("#### Cross-File Checks")
    st.markdown(f"{x_blockers} blockers, {x_warnings} warnings")
    if x_blockers == 0:
        st.progress(1.0)
        st.caption("All cross-references valid")
    else:
        st.progress(0.0)
        st.caption(f"{x_blockers} cross-reference issue(s)")

st.markdown("---")

# ---------------------------------------------------------------------------
# Tabbed detail view
# ---------------------------------------------------------------------------
tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "All Issues",
    "Transporter Issues",
    "Rate Card Issues",
    "Cross-File Issues",
    "SAP to RoaDo Mapping",
    "Clean Output",
])

def style_severity(val):
    if val == "Blocker":
        return "background-color: #FFCCCC; color: #CC0000; font-weight: bold"
    elif val == "Warning":
        return "background-color: #FFF3CD; color: #856404; font-weight: bold"
    return ""

def show_issues_table(df_to_show):
    if df_to_show.empty:
        st.success("No issues found.")
        return
    styled = df_to_show.style.map(style_severity, subset=["Severity"])
    st.dataframe(styled, use_container_width=True, hide_index=True)

with tab1:
    st.subheader("All Issues Found")
    if not issues_df.empty:
        sev_filter = st.multiselect("Filter by severity:", ["Blocker", "Warning"], default=["Blocker", "Warning"])
        filtered = issues_df[issues_df["Severity"].isin(sev_filter)]
        show_issues_table(filtered)
        st.caption(f"Showing {len(filtered)} of {len(issues_df)} issues")
    else:
        st.success("No issues found.")

with tab2:
    st.subheader("Transporter Master Issues")
    st.markdown("**Raw data received:**")
    st.dataframe(transporter_df, use_container_width=True, hide_index=True)
    st.markdown("**Issues found:**")
    t_df = pd.DataFrame([i.to_dict() for i in transporter_issues])
    show_issues_table(t_df)

with tab3:
    st.subheader("Rate Card Issues")
    st.markdown("**Raw data received:**")
    st.dataframe(rate_df, use_container_width=True, hide_index=True)
    st.markdown("**Issues found:**")
    r_df = pd.DataFrame([i.to_dict() for i in rate_issues])
    show_issues_table(r_df)

with tab4:
    st.subheader("Cross-File Validation")
    st.markdown("These issues span both datasets — a reference in one file does not match the other.")
    x_df = pd.DataFrame([i.to_dict() for i in cross_issues])
    show_issues_table(x_df)

with tab5:
    st.subheader("SAP Delivery to RoaDo Order Mapping")
    st.markdown("**Sample SAP delivery (EXPORT):**")
    st.json(SAP_SAMPLE)

    mapped_order, mapping_notes = map_sap_to_roado(SAP_SAMPLE)

    st.markdown("**Field-by-field mapping:**")
    notes_df = pd.DataFrame(mapping_notes)
    st.dataframe(notes_df, use_container_width=True, hide_index=True)

    st.markdown("**Resulting RoaDo API payload:**")
    st.json(mapped_order)

    st.info("Note: vehicle_type is not sent by SAP. The planner must select it manually, "
            "or RoaDo can derive it from weight-based rules or route-to-vehicle mapping configured during setup.")

with tab6:
    st.subheader("Clean Output")

    st.markdown("#### Transporter Master (auto-corrected where possible)")
    clean_t_df = generate_clean_transporter(transporter_df)
    st.dataframe(clean_t_df, use_container_width=True, hide_index=True)

    # Download button for clean CSV
    csv_data = clean_t_df.to_csv(index=False)
    st.download_button(
        label="Download cleaned transporter CSV",
        data=csv_data,
        file_name="kaveri_transporters_cleaned.csv",
        mime="text/csv",
    )

    st.markdown("---")
    st.markdown("#### Items Requiring Client Input")
    client_actions = [
        "**BLOCKER -- T001 / T002**: Confirm if these are the same transporter (same GSTIN). Merge or deactivate one.",
        "**BLOCKER -- T003**: Verify correct PAN -- either update PAN to AAGFH5678K or update GSTIN.",
        "**WARNING -- T004**: Provide GSTIN for Deccan Logistics if applicable. Small transporters may be GST-exempt.",
        "**BLOCKER -- T005**: Provide complete 15-character GSTIN (currently 14 chars).",
        "**WARNING -- T006**: Provide correct email address (current: bharat@gmail -- missing .com).",
        "**WARNING -- R01 / R02**: Clarify which rate applies for Hosur to Chennai Port (Rs 18,500 vs Rs 17,500), or confirm if these are different service levels.",
        "**BLOCKER -- R06**: Provide correct rate for Hosur to Hyderabad (currently Rs 0).",
        "**BLOCKER -- R08**: Add transporter T009 to the master, or correct the code in the rate card.",
        "**WARNING -- R05**: Confirm if the Coimbatore rate will be renewed after Sep 2026.",
        "**WARNING -- R05**: Set a numeric detention cap instead of 'as per actual'.",
    ]
    for action in client_actions:
        st.markdown(f"- {action}")


# ---------------------------------------------------------------------------
# Footer
# ---------------------------------------------------------------------------
st.markdown("---")
st.caption("Built by Arya Sahay for RoaDo Implementation Analyst Assignment  |  Data Readiness Checker v1.0")