Feature: Spreadsheet formula injection
  Scenario: CSV cells start with formula trigger characters
    Given a CSV cell begins with =, +, -, or @
    When the system stores downloadable output
    Then it should reject or sanitize the unsafe value
