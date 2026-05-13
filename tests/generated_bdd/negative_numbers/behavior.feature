Feature: Negative numbers
  Scenario: Financial fields contain negative values
    Given a CSV contains negative appraised values or loan amounts
    When the worker validates rows
    Then the job should reject the file
    And the database should not contain partial result rows
