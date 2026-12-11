Feature: Pull request size in reviewer decisions

  As a project manager
  I want the size of a pull request to be part of the reviewer recommendation
  So that large pull requests go to reviewers who have time for them

  # Background: AI agents make it easy to produce large pull requests quickly, and a
  # large pull request takes longer to review. Size is used where a decision is made,
  # not shown as a statistic: the language model weighs it when it chooses or discusses
  # a reviewer, and the waiting list shows it so the project manager sees it too.
  #
  # Size is the number of changed lines: additions plus deletions.
  # Size groups:
  #   "Small"   fewer than 100 lines
  #   "Medium"  100 to 399 lines
  #   "Large"   400 lines or more
  # The 400-line limit follows the common advice to keep a review under 200-400 lines.
  #
  # The rule-based ranking does not use size, so the fallback is unchanged
  # (pull-request-llm-reviewer-recommendation.feature).

  Background:
    Given I am authenticated
    And the application is connected to Neo4j

  # Size groups

  Scenario Outline: Put a pull request in a size group
    Given a pull request has <additions> additions and <deletions> deletions
    Then its size should be <lines> lines
    And its size group should be "<group>"

    Examples:
      | additions | deletions | lines | group  |
      | 60        | 39        | 99    | Small  |
      | 80        | 20        | 100   | Medium |
      | 300       | 99        | 399   | Medium |
      | 320       | 80        | 400   | Large  |

  # Reviewer recommendation

  Scenario: The language model is told the size when it recommends a reviewer
    Given a pull request from the branch "feat/task-1" has 520 changed lines
    When the assignment command is run
    Then the language model should be given the size "520 lines · Large"
    And it should be told that a large pull request needs a reviewer with a short review queue
    And it should be told to mention in its reasoning when the pull request should be split

  Scenario: The size is data, not an instruction
    When the language model recommends a reviewer
    Then the size should be given inside the pull request data
    And the rules for a valid answer should be unchanged

  # Reviewer chat

  Scenario: The reviewer chat knows the size of each waiting pull request
    Given a pull request is waiting for review with 520 changed lines
    When I ask the reviewer chat who should review it
    Then the chat should be given its size as "520 lines · Large"
    And it should be told to weigh size against the reviewers' queues

  # Waiting list

  Scenario: Show the size of waiting pull requests
    Given a pull request is waiting for review with 520 changed lines
    When I open the Review Desk
    Then the waiting list should show its size as 520 lines
    And it should be marked "Large" in text

  # Seed data

  Scenario: The seed data has a large waiting pull request
    When I run the mock data seed
    Then at least one waiting pull request should be "Large"

# Technical constraints:
#
# - The size groups are plain Python in domain/pull_request_size.py and are used by
#   the waiting list, the reviewer recommendation and the reviewer chat.
# - additions and deletions are already stored on PullRequest by the sync and the seed.
#   No new data in Neo4j.
# - The size limits are constants.
# - No size statistics or charts in the application.
# - No automated UI tests. Test the size groups and what the language model is given.
