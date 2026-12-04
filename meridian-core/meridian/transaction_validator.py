import csv
import logging
import json
import re
from datetime import date
from decimal import Decimal
from pathlib import Path
from .loader import DATA_DIR, load_inputs

LOGGER = logging.getLogger(__name__)
REPORT_PATH = DATA_DIR / "validation_errors.json"
REPORT_PATH_TXT = DATA_DIR / "validation_report.txt"

#validated the date format and returns a date object or None if invalid
def parse_date(value):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value or ""):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None

#loads the relationship manager IDs from a CSV file and returns a set of valid IDs
def load_manager_ids():
    path = DATA_DIR / "meridian_relationship_managers.csv"
    if not path.exists():
        return None

    manager_ids = set()
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        column = "rm_id"
        #check if the required column exists in the csv
        if not reader.fieldnames or column not in reader.fieldnames:
            raise ValueError(f"{path} must contain a {column} column")

        #check for malformed rows and log a warning if found
        for row in reader:
            if row.get(None) or row.get(column) is None:
                LOGGER.warning(
                    "Skipping malformed relationship-manager row at line %d",
                    reader.line_num,
                )
                continue
            if row[column]:
                manager_ids.add(row[column])

    return manager_ids


def validate_record(record, schema, as_of_date, seen_client_ids, manager_ids):
    errors = []
    dates = {}

    """
    Validates a single record against the provided schema and business rules.
    """
    # Validate each field in the record according to the schema
    for field in schema["fields"]:
        name = field["name"]
        #value of the field from the record, defaulting to an empty string if not present
        value = record.get(name, "")
        empty = not value.strip()

        # Determine if the field is required based on the schema and business rules
        required = field.get("required") is True
        #if the field is conditionally required based on other fields, check those conditions
        if name == "date_of_birth":
            required = record.get("client_type") == "Individual"
        #required unless its pending, in which case it can be empty
        elif name == "kyc_review_date":
            required = record.get("kyc_status") != "Pending"

        if required and empty:
            errors.append({"field": name, "message": "Field is required"})
            continue

        if empty:
            continue

        # Validate the field's value against its type and any additional constraints
        pattern = field.get("pattern")
        if pattern and not re.fullmatch(pattern, value):
            errors.append({"field": name, "message": "Invalid format"})


        if name == "client_name" and value != value.strip():
            errors.append({
                "field": name,
                "message": "Must not have leading or trailing spaces"})

    # Validate enum fields against their allowed values
        if field["type"] == "enum" and value not in field["allowed_values"]:
            errors.append({
                "field": name,
                "message": f"Must be one of {field['allowed_values']}"})

    # Validate date and decimal fields with specific rules
        if field["type"] == "date":
            parsed = parse_date(value)
            if parsed is None:
                errors.append({
                    "field": name,
                    "message": "Must be a valid YYYY-MM-DD date"})
                
            else:
                dates[name] = parsed

    # Validate decimal fields with specific rules
        if field["type"] == "decimal":
            if not re.fullmatch(r"\d+\.\d{2}", value):
                errors.append({
                    "field": name,
                    "message": "Must have two decimal places, e.g. 0.00"})

            else:
                amount = Decimal(value)
                if amount < field.get("minimum", 0):
                    errors.append({
                        "field": name,
                        "message": f"Must be at least {field.get('minimum', 0)}"})

                #if the account status is Pending, the amount must be 0.00
                if record.get("account_status") == "Pending" and amount != Decimal("0.00"):
                    errors.append({
                        "field": name,
                        "message": "Must be 0.00 for Pending accounts"})

    #if date of birth is provided for non-Individual clients, it should be empty
    if record.get("client_type") != "Individual" and record.get("date_of_birth", "").strip():
        errors.append({
            "field": "date_of_birth",
            "message": "Must be empty for non-Individual clients"})

    #check business rules that depend on multiple fields and external data
    client_id = record.get(schema["primary_key"], "")
    if client_id:
        
        #if exists in the set that means its seen as a duplicate
        if client_id in seen_client_ids:
            errors.append({
                "field": "client_id",
                "message": f"Duplicate client ID: {client_id}"})
        else:
            seen_client_ids.add(client_id)

    #get the relevant dates for further validation
    registration_date = dates.get("registration_date")
    birth_date = dates.get("date_of_birth")
    review_date = dates.get("kyc_review_date")

    #check that registration date is not after the snapshot date
    #if its none, then it would be caught as a malformed row anyway, so we only check if its not none.
    if registration_date is not None and registration_date > as_of_date:
        errors.append({
            "field": "registration_date",
            "message": "Must not be after the snapshot date"})

    #check age for Individual clients
    if registration_date and birth_date and record.get("client_type") == "Individual":

        #get the age of the client at the time of registration
        age = registration_date.year - birth_date.year

        #adjust the age if the birthday hasn't occurred yet in the registration year
        if (registration_date.month, registration_date.day) < (
            birth_date.month, birth_date.day):
            age -= 1

        if age < 18:
            errors.append({
                "field": "date_of_birth",
                "message": "Individual clients must be at least 18 on registration date"})

    #check KYC review dates
    if record.get("kyc_status") == "Verified" and review_date:
        days_since_review = (as_of_date - review_date).days
        if not 0 <= days_since_review <= 1095:
            errors.append({
                "field": "kyc_review_date",
                "message": "Verified KYC review must be within 1095 days of the snapshot date"})

    #check business rules that depend on specific field values and external data
    for rule in schema.get("business_rules", []):

        #check if the record's region and country match the allowed combinations in the business rules
        region_countries = rule.get("region_countries", {})
        region = record.get("region")
        country = record.get("country")

        #if the region is specified in the business rules and the country does not belong to that region
        if region in region_countries and country not in region_countries[region]:
            errors.append({
                "field": "country",
                "message": f"{country} does not belong to region {region}"})


    #check account type and client type combinations
    if (record.get("account_type") == "Retirement"
        and record.get("client_type") != "Individual"):

        errors.append({
            "field": "account_type",
            "message": "Retirement accounts are only for Individual clients"})

    #if the account type is Margin and the risk profile is not Moderate or Aggressive
    if (record.get("account_type") == "Margin"
        and record.get("risk_profile") not in {"Moderate", "Aggressive"}):

        errors.append({
            "field": "risk_profile",
            "message": "Margin accounts require Moderate or Aggressive risk"})

    #check relationship manager ID against the loaded manager IDs
    #wrote rm_id instead of relationship_manager_id here before so i had to change it
    manager_id = record.get("relationship_manager_id", "")
    
    #if the manager ID is provided, check if it exists in the loaded manager IDs
    if manager_id:
        #if the list doesnt exist.
        if manager_ids is None:
            errors.append({
                "field": "relationship_manager_id",
                "message": "Cannot check ID: relationship managers file is missing"})

        #passed in unknown id
        elif manager_id not in manager_ids:
            errors.append({
                "field": "relationship_manager_id",
                "message": f"Unknown relationship-manager ID: {manager_id}"})

    #return the list of errors found in the row
    return errors

"""
Validates all records against the schema and business rules.
Iterate through each record and call validate_record to collect any validation errors on each line
"""
def validate_records(schema, records):
    as_of_date = parse_date(schema.get("as_of_date", ""))
    if as_of_date is None:
        raise ValueError("Schema as_of_date must be a valid YYYY-MM-DD date")

    manager_ids = load_manager_ids()
    seen_client_ids = set()
    all_errors = []

    for record_number, record in enumerate(records, start=1):
        record_errors = validate_record(
            record, schema, as_of_date, seen_client_ids, manager_ids)
        
        for error in record_errors:
            error["record_number"] = record_number
            all_errors.append(error)

    return all_errors
