import csv
import json
import logging
from pathlib import Path

#creating a path to the data directory and the schema file
DATA_DIR = Path(__file__).resolve().parents[2] / "data"
SCHEMA_PATH = DATA_DIR / "client_records_schema.json"

#setting up logging
logger = logging.getLogger(__name__)

def load_schema():
    """Load the schema from the JSON file."""
    try:
        with SCHEMA_PATH.open(encoding="utf-8") as f:
            return json.load(f)
        
    #error handling
    except FileNotFoundError:
        raise FileNotFoundError("Schema file not found.")
    except json.JSONDecodeError:
        raise ValueError("Invalid JSON in schema file.")


"""
Loads a CSV file and returns a list of records as dictionaries. 
Each dictionary represents a row in the CSV file, with keys corresponding to the header fields.
"""
def load_csv_file(file_path, expected_fields):
    records = []

    with file_path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file)
        header = next(reader, None)

        if header is None:
            raise ValueError(f"CSV file is empty: {file_path}")

        #dont care about the order of the fields, but check if they are all present and unique
        if len(header) != len(set(header)) or set(header) != set(expected_fields):
            raise ValueError(
                f"Unexpected CSV header in {file_path}: {header}"
            )

        expected_count = len(header)

        #check for malformed rows and log a warning if found
        for row in reader:
            line_number = reader.line_num

            if len(row) != expected_count:
                logger.warning(
                    "Skipping malformed row at line %d: expected %d fields, got %d",
                    line_number,
                    expected_count,
                    len(row),
                )
                continue

            records.append(dict(zip(header, row)))

    return records

def load_inputs():
    schema = load_schema()
    #get the dataset name from the schema. make it reusable.
    #it should be a csv file.
    dataset_name = schema.get("dataset")

    #if it doesn't exist, raise an error.
    if not dataset_name:
        raise ValueError("Dataset name is not specified in the schema.")

    #get the fields from the schema. make it reusable.
    fields = schema.get("fields")
    if not isinstance(fields, list):
        raise ValueError("Schema must contain a fields list.")

    # Use the CSV data filename, even if the schema's dataset value has
    # a different extension.
    expected_fields = [field["name"] for field in fields]
    data_path = DATA_DIR / dataset_name
    records = load_csv_file(data_path, expected_fields)

    #return the schema and data as a tuple
    return schema, records

if __name__ == "__main__":
    schema, records = load_inputs()
    print(f"Loaded {len(records)} records from {schema['dataset']}")
