from pathlib import Path

import pytest

from sql_checks import analyze_sql_file, format_findings


ROOT = Path(__file__).parents[1]


def _problem_findings():
    return analyze_sql_file(ROOT / "sample_data" / "problems.sql", ROOT / "sample_data" / "problems")


def test_duplicate_join_keys_are_reported():
    findings = _problem_findings()
    duplicate = [finding for finding in findings if finding.kind == "Duplicate join keys"]
    assert duplicate
    assert duplicate[0].severity == "high"
    assert duplicate[0].row_count == 2
    assert duplicate[0].examples == ("1",)


def test_null_values_are_reported():
    findings = _problem_findings()
    nulls = [finding for finding in findings if finding.kind == "NULL values"]
    assert {(finding.table, finding.column) for finding in nulls} == {
        ("customers", "name"), ("orders", "customer_id")
    }
    assert all(finding.row_count == 1 for finding in nulls)


def test_inconsistent_text_is_reported():
    findings = _problem_findings()
    inconsistent = [finding for finding in findings if finding.kind == "Inconsistent text"]
    assert len(inconsistent) == 1
    assert inconsistent[0].table == "customers"
    assert inconsistent[0].column == "region"
    assert inconsistent[0].row_count == 2


def test_planted_problems_are_reported():
    findings = analyze_sql_file(ROOT / "sample_data" / "problems.sql", ROOT / "sample_data" / "problems")
    kinds = {finding.kind for finding in findings}
    assert {"Duplicate join keys", "NULL values", "Inconsistent text"} <= kinds
    assert all(len(finding.examples) <= 3 for finding in findings)
    assert "HIGH" in format_findings(findings)


def test_clean_case_has_no_findings():
    findings = analyze_sql_file(ROOT / "sample_data" / "clean.sql", ROOT / "sample_data" / "clean")
    assert findings == []
    assert "CLEAN" in format_findings(findings)


def test_missing_csv_folder_is_reported(tmp_path):
    with pytest.raises(ValueError, match="No CSV files found"):
        analyze_sql_file(ROOT / "sample_data" / "clean.sql", tmp_path)


def test_bad_csv_is_reported(tmp_path):
    bad_csv = tmp_path / "customers.csv"
    bad_csv.write_bytes(b"\xff\xfe\x00\x00\x80\x81")
    with pytest.raises(Exception):
        analyze_sql_file(ROOT / "sample_data" / "clean.sql", tmp_path)
