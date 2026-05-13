Feature: Concurrent same-file uploads
  Scenario: Multiple users upload identical content at the same time
    Given three users upload the same CSV content concurrently
    When each job is started
    Then each upload should get its own job id
    And each job should complete independently
