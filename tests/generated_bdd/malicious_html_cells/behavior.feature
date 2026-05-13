Feature: Malicious text cells
  Scenario: CSV text contains script-like content
    Given a CSV string cell contains script markup
    When the backend stores and returns results
    Then unsafe content should be rejected or sanitized
