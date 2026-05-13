Feature: Repeated upload click
  Scenario: User clicks upload multiple times on the same tab and same file
    Given a job has been initialized
    When the same file is uploaded twice before processing
    Then both uploads may succeed as replacement writes
    When processing has started
    Then further upload attempts for that job should be rejected
