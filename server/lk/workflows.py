"""Milestones for each department, and which of them the app can tick by itself."""

TYPES = ("sea_export", "sea_import", "air_export", "air_import")

DEFAULT_STEPS = {
    "sea_export": [
        "Job Created", "Shipping Instruction Received", "Invoice and Packing List Received",
        "Checklist Preparing", "Prepared Checklist", "BL Instruction & Bill Generated",
        "Bill Assessment First Copy", "Cargo Movement", "Bill Goes to Let Export",
        "Gatepass Generation (Stuffing Completed)", "FCL Form 13 Applied (If FCL)",
        "Shipping Bill EIR, Let Export, Gatepass Submission", "Document Verified (Before Sailing)",
        "Sailing Completed", "EGM - Normal (INMAA-1 CCTL/CITPL)", "EGM - Transhipment (INKAT1/INENN1)",
        "Accounts Processing Done", "Incentive Processed", "Job Closed"],
    "sea_import": [
        "Job Created", "KYC", "Invoice and Packing List", "IGM Manifest", "Checklist", "Filing of BL",
        "First copy", "Duty payment", "OOC", "Delivery completed", "Accounts processed", "Job Closed"],
    "air_export": [
        "Job Created", "Shipping Instruction", "AWB Instruction", "Cargo Ready Status", "Checklist Approval",
        "Shipping Bill Filing", "TC Generation", "LEO Copy", "Flight Status", "EGM Status", "DBK Status",
        "Accounts Processing", "Job Closed"],
    "air_import": [
        "Job Created", "Invoice and P-List Received", "Checklist Approval", "Consol Manifest Filing Status",
        "Bill Filing", "Duty Payment", "Bill Registration", "OOC", "Accounts Processed", "Job Closed"],
}

# What the customer has to send, before anyone changes the list under Administration
DEFAULT_PAPERS = {
    "sea_export": ["Commercial invoice", "Packing list", "Shipping instruction", "KYC papers (IEC, GST, PAN)", "VGM declaration"],
    "sea_import": ["Commercial invoice", "Packing list", "Bill of lading", "KYC papers (IEC, GST, PAN)", "Insurance copy"],
    "air_export": ["Commercial invoice", "Packing list", "Shipping instruction", "KYC papers (IEC, GST, PAN)"],
    "air_import": ["Commercial invoice", "Packing list", "Air waybill", "KYC papers (IEC, GST, PAN)", "Insurance copy"],
}

FIRST, LAST = "Job Created", "Job Closed"

# file kind -> milestone names completed when that file is added or generated
AUTO_TICK = {
    "checklist": {"Prepared Checklist", "Checklist Approval", "Checklist"},
    "bl": {"BL Instruction & Bill Generated"},
    "awb": {"AWB Instruction"},
}

# Spellings used by the old dashboard
LEGACY_NAMES = {
    "Shipping Bill Processing Done": "Accounts Processing Done",
    "Accounts proccessed": "Accounts processed", "Filling of BL": "Filing of BL",
    "Close job": LAST, "Close Job": LAST,
}


def clean_steps(names):
    """Admin-edited list: keep it non-empty, unique, and bracketed by the two fixed steps."""
    out = []
    for n in names:
        n = " ".join(str(n).split())
        if n and n not in out and n not in (FIRST, LAST):
            out.append(n)
    return [FIRST] + out + [LAST]
