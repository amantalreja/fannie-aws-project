Feature: Broken CSV quoting
  Scenario: A quote is opened but never closed
    Given a CSV contains an unclosed quoted cell
    When the worker reads the file
    Then the job should fail clearly
    And the system should not write partial results
