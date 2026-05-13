Feature: Unsupported encoding
  Scenario: CSV is encoded as UTF-16
    Given a file has unsupported encoding
    When the worker decodes it as UTF-8
    Then the job should fail clearly
    And no partial result rows should be written
