Feature: Area-based reviewer suggestions

  As a project manager
  I want reviewer suggestions to consider the type of work and spread the work out
  So that a stuck pull request goes to someone with matching experience, without overloading one person

  # Changes the ranking used by stuck-pr-suggestions.feature. It uses the areas from
  # pull-request-areas.feature. The ranking stays deterministic and explainable.
  # Experience in an area is the number of past pull requests a developer authored or
  # was assigned to review that touch the area. Merged and closed pull requests count.
  # The relevance part of the score (40 points) uses this instead of words in the title.
  # The workload part (40 points) and experience level part (20 points) are unchanged.

  Background:
    Given pull requests are classified into areas
    And a pull request is stuck

  # Area experience

  Scenario: Count experience per area
    Given "Peter" authored 2 and reviewed 3 pull requests that touch "DevOps"
    When the experience of "Peter" is calculated
    Then "Peter" should have 5 pull requests of experience in "DevOps"

  Scenario: A pull request counts once per area
    Given "Peter" both authored and was assigned to review the same pull request
    When the experience of "Peter" is calculated
    Then that pull request should be counted once

  Scenario: Experience only counts the areas of the stuck pull request
    Given the stuck pull request touches "DevOps"
    And "Karen" has experience only in "Frontend"
    When the suggestion is calculated
    Then "Karen" should get no relevance points

  Scenario: More experience in the area ranks higher
    Given the stuck pull request touches "DevOps"
    And "Ole" has 6 pull requests of experience in "DevOps"
    And "Karen" has 2 pull requests of experience in "DevOps"
    And they are equally busy
    When the suggestion is calculated
    Then "Ole" should rank above "Karen"

  Scenario: A pull request with several areas
    Given the stuck pull request touches "Frontend" and "Backend"
    When the suggestion is calculated
    Then experience in both areas should count towards relevance

  Scenario: Developers without history in the area
    Given nobody has experience in the areas of the stuck pull request
    When the suggestion is calculated
    Then relevance should give no points to anyone
    And the explanation should say that no developer has experience in these areas

  Scenario: Pull requests without areas fall back to title words
    Given the stuck pull request has no stored areas
    When the suggestion is calculated
    Then relevance should be based on words in the title as before

  Scenario: The explanation names the areas and counts
    When I ask the chat about the stuck pull request
    Then the explanation should list its areas
    And the suggested reviewer's experience in each area

  # Avoid piling on one reviewer

  Scenario: Earlier suggestions count as extra workload
    Given three pull requests are stuck
    And "Ole" is the best match for all three
    When the suggestions are calculated in the order of the table
    Then each suggestion already given to "Ole" should count as one extra item of workload for "Ole" in the next suggestion

  Scenario: Suggestions are spread over reviewers
    Given several stuck pull requests that "Ole" would win on their own
    When the suggestions are calculated
    Then "Ole" should not be suggested for all of them
    And some should be suggested to the next best reviewers

  Scenario: The order is stable
    When the suggestions are calculated twice for the same data
    Then every pull request should get the same suggestion both times
    And the longest waiting pull request should be handled first

  Scenario: The explanation mentions the extra workload
    Given earlier suggestions added workload to a reviewer
    When I ask the chat about a pull request suggested to that reviewer
    Then the explanation should say how many earlier suggestions were counted

  # Calls to the language model
  # The model is on a free plan with a rate limit, so calls are kept to a minimum.

  Scenario: Recalculating suggestions never calls the model
    Given the suggestions shift because a new pull request became stuck
    When the dashboard is shown again
    Then the language model should not be called
    And only the table values should change

  Scenario: One call per chat message
    When I send a chat message
    Then the model should be called once for that message
    And no other pull request should cause a call

  Scenario: Reloading never calls the model
    Given I asked the chat why a reviewer is suggested
    When the dashboard reloads
    Then the model should not be called again

  Scenario: A rate limit does not break the dashboard
    Given the model answers with a rate limit
    When I send a chat message
    Then the chat should state that the assistant is unavailable
    And the tables should still be displayed
    And sending the message again should try once more

# Technical constraints:
#
# - Plain Python in stuck_suggestions.py and developer_scoring.py, reusing the
#   existing score structure. No language model in the ranking.
# - Area experience is read from Neo4j with one read-only query for all developers.
# - The extra workload from earlier suggestions is passed in as numbers, so the ranking
#   stays a pure function of its inputs.
# - Do not change what the language model is asked: it still only writes prose from the facts.
# - Do not add automated UI tests. Test the counting, the ranking and the spreading.
