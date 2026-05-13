Feature: Missing values
  Scenario: Required numeric cells are blank
    Given a CSV row has blank required values
    When the worker parses the file
    Then the job should fail
    And no result rows should remain for that job
