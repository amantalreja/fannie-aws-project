Feature: Million-row CSV upload
  Scenario: A very large CSV is uploaded
    Given a valid CSV containing 1,000,000 property rows
    When the user uploads the file through the deployed API
    Then the system should either reject it at a documented upload limit or process it without silent timeout
    And the result should be observable through the job API
