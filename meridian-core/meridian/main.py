import json
import logging

from loader import DATA_DIR, load_inputs
from transaction_validator import validate_records # type: ignore


LOGGER = logging.getLogger(__name__)
REPORT_PATH = DATA_DIR / "validation_errors.json"
REPORT_PATH_TXT = DATA_DIR / "validation_report.txt"

"""
Main entry point for the validation script.
Logs the results of the validation and writes a report to a JSON file.
Returns:
    0 if all records are valid,
    1 if there are validation errors,
    2 if an exception occurred during processing.
"""
def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    try:
        schema, records = load_inputs()
        errors = validate_records(schema, records)
    except (OSError, ValueError, KeyError):
        LOGGER.exception("Validation could not be completed.")
        return 2

    report = {
        "source_file": schema["dataset"],
        "records_checked": len(records),
        "error_count": len(errors),
        "errors": errors,
    }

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
                    f"{error['message']}\n"
                )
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

    LOGGER.info("Validation report saved to %s", REPORT_PATH)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())