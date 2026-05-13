Feature: Huge wrong-format file
  Scenario: A very large body is uploaded with CSV extension but wrong contents
    Given a large non-CSV body is uploaded as text/csv
    When the system accepts or rejects the upload
    Then the outcome should be explicit
    And processing should not leave result rows for invalid content
