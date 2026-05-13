Feature: Zero-byte file
  Scenario: Empty file body
    Given the uploaded body has zero bytes
    When the upload endpoint receives it
    Then the endpoint should return a validation error
