Feature: Upload rate abuse
  Scenario: A malicious user creates many uploads quickly
    Given one source creates hundreds of upload init requests
    When the API receives the burst
    Then throttling, quota, or another cost-control should activate
