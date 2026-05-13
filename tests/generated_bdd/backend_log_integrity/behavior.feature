Feature: Backend log integrity
  Scenario: A failing upload has observable backend logs
    Given a job fails during worker parsing
    When CloudWatch logs are inspected
    Then the logs should contain structured job evidence
    And they should not contain messy uncaught stack traces
