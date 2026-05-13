Feature: Worker timeout
  Scenario: Worker processing exceeds Lambda timeout
    Given a very large CSV creates processing pressure
    When the worker exceeds its timeout
    Then the timeout should be visible in job state or logs
    And partial result rows should not remain
