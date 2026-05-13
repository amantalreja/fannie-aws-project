Feature: Interrupted upload
  Scenario: User connection breaks before upload completes
    Given a job has been initialized
    But no file object is uploaded
    When processing is started
    Then the API should return a conflict and not queue work
