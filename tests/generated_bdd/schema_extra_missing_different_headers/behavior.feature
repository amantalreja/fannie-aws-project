Feature: Schema mismatch
  Scenario: Headers do not match the expected schema
    Given one CSV has extra columns
    And one CSV has missing columns
    And one CSV has completely different header names
    When the worker validates schema
    Then mismatches should fail explicitly
