Feature: Partial failure atomicity
  Scenario: A late bad row appears after many valid rows
    Given rows 1 through 99,999 are valid
    And row 100,000 has a critical type error
    When the job fails
    Then the database should not contain the first 99,999 result rows
