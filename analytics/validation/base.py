"""
base.py
=======
Shared data structures for the validation module.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Severity constants
CRITICAL = "CRITICAL"
WARNING  = "WARNING"
INFO     = "INFO"


@dataclass
class ValidationCheck:
    """
    Represents a single atomic validation check.

    Attributes
    ----------
    name:     Short snake_case identifier (e.g. ``kpi_totals_match``).
    passed:   True if the check succeeded.
    severity: ``CRITICAL`` → failure causes non-zero exit.
              ``WARNING``  → reported but does not fail the pipeline.
              ``INFO``     → informational only.
    message:  Human-readable one-liner.
    details:  Optional structured data for the report JSON.
    """

    name: str
    passed: bool
    severity: str
    message: str
    details: dict | None = None


@dataclass
class ValidatorResult:
    """
    Aggregated result from one validator (e.g. KPIValidator).

    Properties
    ----------
    passed:            True if no CRITICAL check failed.
    critical_failures: List of CRITICAL checks that did not pass.
    warning_failures:  List of WARNING checks that did not pass.
    """

    validator_name: str
    checks: list[ValidationCheck] = field(default_factory=list)

    def add(self, check: ValidationCheck) -> None:
        self.checks.append(check)

    @property
    def passed(self) -> bool:
        return all(c.passed for c in self.checks if c.severity == CRITICAL)

    @property
    def critical_failures(self) -> list[ValidationCheck]:
        return [c for c in self.checks if not c.passed and c.severity == CRITICAL]

    @property
    def warning_failures(self) -> list[ValidationCheck]:
        return [c for c in self.checks if not c.passed and c.severity == WARNING]

    @property
    def total_checks(self) -> int:
        return len(self.checks)

    @property
    def passed_count(self) -> int:
        return sum(1 for c in self.checks if c.passed)

    @property
    def failed_critical_count(self) -> int:
        return len(self.critical_failures)

    def to_dict(self) -> dict:
        return {
            "validator":       self.validator_name,
            "passed":          self.passed,
            "total_checks":    self.total_checks,
            "passed_checks":   self.passed_count,
            "failed_critical": self.failed_critical_count,
            "failed_warnings": len(self.warning_failures),
            "checks": [
                {
                    "name":     c.name,
                    "passed":   c.passed,
                    "severity": c.severity,
                    "message":  c.message,
                    "details":  c.details,
                }
                for c in self.checks
            ],
        }
