import json
import logging
import csv
import argparse
from collections import Counter
from .loader import DATA_DIR, load_inputs
from .transaction_validator import validate_records # type: ignore


LOGGER = logging.getLogger(__name__)
REPORT_PATH = DATA_DIR / "validation_errors.json"
REPORT_PATH_TXT = DATA_DIR / "validation_report.txt"
CLEAN_RECORDS_PATH = DATA_DIR / "clean_client_records.csv"

"""
Main entry point for the validation script.
Logs the results of the validation and writes a report to a JSON file.
Returns:
    0 if all records are valid,
    1 if there are validation errors,
    2 if an exception occurred during processing.
"""
def main():
    #parse command-line arguments
    parser = argparse.ArgumentParser(description="Meridian client-record tools")
    parser.add_argument(
        "--validate",
        action="store_true",
        help="validate client records and write the reports")
    args = parser.parse_args()

    if not args.validate:
        parser.print_help()
        return 2

    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    try:
        #load the schema and records from the input files and errors
        schema, records = load_inputs()
        errors = validate_records(schema, records)
        error_counts = Counter(error["field"] for error in errors)

    except (OSError, ValueError, KeyError):
        LOGGER.exception("Validation could not be completed.")
        return 2

    report = {
        "source_file": schema["dataset"],
        "records_checked": len(records),
        "error_count": len(errors),
        "error_counts_by_field": dict(error_counts),
        "errors": errors}

    try:
        with REPORT_PATH.open("w", encoding="utf-8") as file:
            json.dump(report, file, indent=2, ensure_ascii=False)

        with REPORT_PATH_TXT.open("w", encoding="utf-8") as file:
            file.write(
                f"Records checked: {len(records)}\n"
                f"Errors found: {len(errors)}\n\n"
            )

            for error in errors:
                file.write(
                    f"Record {error['record_number']}, {error['field']}: "
                    f"{error['message']}\n")

            invalid_record_numbers = {error["record_number"] for error in errors}

            #get the field names from the schema
            fieldnames = [field["name"] for field in schema["fields"]]

            # Filter out invalid records based on their record numbers
            clean_records = [record for i, record in enumerate(records, start=1) if i not in invalid_record_numbers]

            with CLEAN_RECORDS_PATH.open("w", newline="", encoding="utf-8") as csvfile:
                writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(clean_records)

            
    except OSError:
        LOGGER.exception("Could not write validation report.")
        return 2

    for error in errors:
        LOGGER.error(
            "Record %d, %s: %s",
            error["record_number"],
            error["field"],
            error["message"],
        )

    #log summary of validation results
    LOGGER.info("Validation report saved to %s", REPORT_PATH)
    LOGGER.info("Text report saved to %s", REPORT_PATH_TXT)

    LOGGER.info("Clean records saved to %s", CLEAN_RECORDS_PATH)

    #return 1 if there are errors, otherwise return 0
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
