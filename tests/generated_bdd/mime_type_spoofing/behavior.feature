Feature: MIME type spoofing
  Scenario: A PNG image is named data.csv
    Given a file is named data.csv
    But its content type and bytes are image data
    When the backend processes it
    Then content validation should reject it
