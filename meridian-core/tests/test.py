import unittest
import tempfile
from pathlib import Path
from meridian.loader import load_schema
from meridian.transaction_validator import validate_records
from unittest.mock import patch


def record(**kwargs):
    """Helper function to create a record with default values."""
    defaults = {
        "client_id": "MCM-001232",
        "client_name": "John Doe",
        "client_type": "Individual",
        "account_type": "Brokerage",
        "account_status": "Active",
        "region": "North America",
        "country": "United States",
        "email": "test@example.com",
        "phone": "+1-555-555-0101",
        "date_of_birth": "1989-03-06",
        "registration_date": "2017-08-06",
        "risk_profile": "Moderate",
        "portfolio_value_usd": "10000.00",
        "relationship_manager_id": "RM-019",
        "kyc_status": "Verified",
        "kyc_review_date": "2024-10-16"
    }
    defaults.update(kwargs)
    return defaults

class RunValidationTest(unittest.TestCase):
    #class-level setup to load the schema once for all tests
    @classmethod
    def setUpClass(cls):
        cls.schema = load_schema()

    #test method to validate a record with valid data
    @patch("meridian.transaction_validator.load_manager_ids", return_value={"RM-019"})
    def test_valid_record_has_no_errors(self, _mock_manager_ids):
        errors = validate_records(self.schema, [record()])
        self.assertEqual(errors, [])


    @patch("meridian.transaction_validator.load_manager_ids", return_value={"RM-019"})
    def test_invalid_email_is_reported(self, _mock_manager_ids):
        errors = validate_records(
            self.schema,
            [record(email="not-an-email")])
        
        self.assertIn("email", [error["field"] for error in errors])

    @patch("meridian.transaction_validator.load_manager_ids", return_value={"RM-019"})
    def test_duplicate_client_id_is_reported(self, _mock_manager_ids):
        errors = validate_records(
            self.schema,
            [record(), record()])
        
        duplicate_errors = [
            error for error in errors
            if error["field"] == "client_id"]
        
        self.assertEqual(len(duplicate_errors), 1)


if __name__ == "__main__":
    unittest.main()