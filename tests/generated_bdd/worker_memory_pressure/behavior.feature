Feature: Worker memory pressure
  Scenario: A file is small enough to upload but too large to materialize safely in memory
    Given a CSV contains 500,000 rows
    When the worker reads the file into memory
    Then memory failure or timeout should be visible as a failed job
    And no partial results should be left behind
