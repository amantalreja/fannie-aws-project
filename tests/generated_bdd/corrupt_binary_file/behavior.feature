Feature: Corrupt file upload
  Scenario: Binary corruption in a CSV upload
    Given a file named corrupt.csv contains invalid binary bytes
    When the user uploads and starts processing
    Then the job should fail clearly
    And no result rows should be written
