Feature: Trailing spaces
  Scenario: Cells contain leading and trailing spaces
    Given required cells have extra whitespace
    When values are cast
    Then the worker should trim the cells and complete processing
