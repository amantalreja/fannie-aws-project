Feature: Maximum size boundary
  Scenario: Upload exactly at and one byte above the allowed size
    Given a configured maximum upload size
    When a file exactly at the limit is uploaded
    Then the result should match the documented limit behavior
    When a file one byte over the limit is uploaded
    Then it should be rejected
