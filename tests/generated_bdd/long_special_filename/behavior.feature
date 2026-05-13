Feature: Long special filename
  Scenario: Filename contains many characters and symbols
    Given a CSV filename is very long and contains special characters
    When a user initializes, uploads, and starts the job
    Then the file should be safely stored and processed
