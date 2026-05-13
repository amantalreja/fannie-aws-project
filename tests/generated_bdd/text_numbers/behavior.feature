Feature: Text numbers
  Scenario: Numeric cells are quoted text but parseable
    Given numeric CSV cells are quoted as text
    When the worker casts the values
    Then the job should complete successfully
