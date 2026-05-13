Feature: Ragged CSV rows
  Scenario: Some rows have more comma-separated cells than the header
    Given a CSV row contains extra comma-delimited values
    When the worker parses the file
    Then the file should fail validation instead of ignoring extra values
