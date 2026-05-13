Feature: Header capitalization
  Scenario: Correct header names use different capitalization
    Given a CSV has the expected column names with different capitalization
    When the worker validates the Glue schema
    Then the mismatch should be reported clearly
