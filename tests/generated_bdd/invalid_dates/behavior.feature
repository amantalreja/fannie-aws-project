Feature: Invalid dates
  Scenario: An uploaded file contains an invalid date in an unexpected column
    Given a CSV includes valuation_date with an impossible date
    When the worker validates the file
    Then the system should reject unexpected invalid data
    And it should not silently ignore the bad column
