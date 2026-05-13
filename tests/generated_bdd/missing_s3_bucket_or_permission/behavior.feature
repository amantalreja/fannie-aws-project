Feature: Missing S3 bucket or permission
  Scenario: The job points to a missing upload bucket
    Given a job has been initialized
    And its input bucket is changed to a nonexistent bucket for this test job
    When the upload endpoint writes the file
    Then the request should fail instead of reporting a successful upload
