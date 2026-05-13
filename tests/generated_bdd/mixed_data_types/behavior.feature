Feature: Mixed data types
  Scenario: Numeric columns contain text values
    Given a CSV has text in numeric fields such as appraised_value and fico
    When the worker parses the file
    Then the job should fail with a validation error
    And no partial results should be saved
