Feature: Fall back to backup OpenRouter models

  As a project manager
  I want the application to try backup free models when the primary model fails
  So that AI features keep working when one free model is unavailable or rate limited

  # Applies to every language-model call: task specifications, developer and
  # reviewer recommendations, and the reviewer chat.
  # Order: the primary model, then each backup model in the configured order.
  # The rule-based fallback in task-llm-developer-recommendation.feature
  # still applies when every model fails.

  Background:
    Given the project manager is authenticated
    And the OpenRouter API is configured

  Scenario: The primary model answers
    When a language-model request is made
    Then the answer from the primary model should be used
    And no backup model should be called

  Scenario Outline: A backup model answers when the primary model fails
    Given backup models are configured
    And the primary model <problem>
    When a language-model request is made
    Then the same request should be sent to the first backup model
    And the answer from the first model that succeeds should be used

    Examples:
      | problem                       |
      | is unavailable                |
      | is rate limited               |
      | times out                     |
      | returns an empty answer       |

  Scenario: Backup models are tried in order
    Given backup models "B1" and "B2" are configured
    And the primary model and "B1" have failed
    When a language-model request is made
    Then the request should be sent to "B2"
    And its answer should be used

  Scenario: Backup models are optional
    Given no backup models are configured
    And the primary model has failed
    When a language-model request is made
    Then the request should fail with a message that is safe to show

  Scenario: Every model fails
    Given backup models are configured
    And the primary model and all backup models have failed
    When a language-model request is made
    Then the request should fail with a message that is safe to show
    And developer and reviewer recommendations should use the rule-based recommendation

  Scenario: An invalid model answer does not trigger a backup model
    Given the primary model answers with something that is not the requested JSON
    When the developer recommendation is evaluated
    Then no backup model should be called
    And the rule-based recommendation should be used

  Scenario: Backups use the same API key
    Given backup models are configured
    When a backup model is called
    Then the same OpenRouter API key and https base URL should be used
