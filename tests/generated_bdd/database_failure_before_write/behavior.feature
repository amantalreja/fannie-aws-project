Feature: Database failure before result write
  Scenario: The file uploads successfully but the database is unavailable before writes
    Given the input file is valid
    And DynamoDB result writes are unavailable
    When the worker attempts to persist results
    Then the job should fail clearly
    And no partial result rows should remain
