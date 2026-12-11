Feature: AI review agents

  As a project manager
  I want five AI review agents, each with its own focus, to review a waiting pull request
  So that I can see how much they agree and which pull requests may need less human review time

  # Shown in the "Waiting for review" list on the Review Desk (review-page.feature).
  # The five agents and their focus:
  #   - Security: secrets, input validation, authentication, permissions, risky configuration
  #   - Correctness: logic errors, edge cases, error handling, regressions
  #   - Testing: whether the changes are covered by meaningful tests
  #   - Conventions: project rules such as layering, type hints, naming and configuration files
  #   - Simplicity: size, duplication, unnecessary abstraction and scope creep
  # Each agent is a separate language-model request with only its own focus in the prompt,
  # so no agent sees another agent's answer.
  # Real pull requests are reviewed by the agents on request, using the diff from GitHub.
  # Seeded pull requests have no real diff, so the mock data seed gives them agent
  # results directly.
  # Agent results are stored in Neo4j with the pull request. They are display-only:
  # nothing is written to GitHub, and the reviewer is not changed.

  Background:
    Given the project manager is authenticated
    And the application is connected to Neo4j
    And Neo4j contains waiting pull requests

  # Running the agents

  Scenario: Run the agents on a real pull request
    Given GitHub and the OpenRouter API are configured
    And a waiting pull request that is not seeded
    When I choose that pull request and press "Run agents"
    Then its diff should be read from GitHub
    And each of the five agents should be asked to review its title and diff
    And each agent should answer "approve" or "changes" with a one-line reason
    And the progress of each agent should be shown while it runs
    And the results should be stored with the pull request

  Scenario: There is one "Run agents" button
    When I open the Review Desk
    Then one "Run agents" button should be shown with the waiting list
    And it should only offer waiting pull requests that are not seeded

  Scenario: The agents only run when asked
    When I open the Review Desk or interact with the page
    Then no agent request should be sent until "Run agents" is pressed

  Scenario: Running the agents again replaces the results
    Given the agents have already reviewed a pull request
    When I run the agents on it again
    Then the new results should replace the old ones

  Scenario: Results survive a reload and a sync
    Given the agents have reviewed a pull request
    When I reload the page or press "Sync now"
    Then the agent results should still be displayed

  Scenario: A pull request that has not been reviewed
    Given a waiting pull request has no agent results
    Then its agent column should be empty

  Scenario: The button is disabled without configuration
    Given OPENROUTER_API_KEY, GITHUB_TOKEN or GITHUB_REPOSITORY is missing
    Then the "Run agents" button should be disabled
    And its help text should name the missing settings

  Scenario: GitHub fails while reading the diff
    Given GitHub is unavailable or rate limited
    When I press "Run agents"
    Then an error message should be displayed without internal details
    And no agent request should be sent
    And earlier agent results should be kept

  # Agreement and review level

  Scenario: Show the agreement
    Given 4 of the 5 agents answered "approve"
    Then the agent column should show "4/5 (80%)"

  Scenario Outline: Colour the agent columns
    Given <approvals> of the 5 agents answered "approve"
    And the review level is "<level>"
    Then the agent column should be <agents colour>
    And the review level should be <level colour>
    And the text should still say the agreement and the level, so the colour is not the only signal

    Examples:
      | approvals | level        | agents colour | level colour |
      | 5         | Fast-track   | green         | green        |
      | 4         | Light review | amber         | amber        |
      | 4         | Human review | amber         | red          |
      | 3         | Human review | red           | red          |

  Scenario: Every agent approves
    Given all 5 agents answered "approve"
    And the pull request does not have the priority "critical"
    Then the review level should be "Fast-track"

  Scenario: A critical pull request is never fast-tracked
    Given all 5 agents answered "approve"
    And the pull request has the priority "critical"
    Then the review level should be "Light review"

  Scenario: Four agents approve
    Given 4 of the 5 agents answered "approve"
    And the Security agent answered "approve"
    Then the review level should be "Light review"

  Scenario: The Security agent blocks
    Given 4 of the 5 agents answered "approve"
    And the Security agent answered "changes"
    Then the review level should be "Human review"

  Scenario: Three or fewer agents approve
    Given 3 of the 5 agents answered "approve"
    Then the review level should be "Human review"

  Scenario: See why each agent decided
    Given the agents have reviewed a pull request
    When I open the agent details for that pull request
    Then each agent's name, verdict and reason should be displayed

  # Invalid answers and failures

  Scenario Outline: An agent's answer is rejected
    Given the <agent> agent <problem>
    Then that agent should be shown as "unavailable"
    And it should count as not approving
    And the other agents' results should still be shown

    Examples:
      | agent    | problem                                              |
      | Testing  | does not answer with the requested JSON              |
      | Security | answers with a verdict other than approve or changes |
      | Security | fails on every configured model                      |

  Scenario: An unavailable agent prevents fast-tracking
    Given 4 agents answered "approve"
    And 1 agent is "unavailable"
    Then the review level should not be "Fast-track"

  # Configuration

  Scenario: Each agent uses a different free model
    Given OPENROUTER_REVIEW_AGENT_MODELS is not set
    When the agents review a pull request
    Then each of the five agents should ask a different free model
    And each agent should fall back to the backup models from OPENROUTER_FALLBACK_MODELS

  Scenario: Fewer agent models than agents are re-used
    Given OPENROUTER_REVIEW_AGENT_MODELS is "a,b"
    Then the agents should use "a", "b", "a", "b" and "a" in the order of the agents

  # Seeded data

  Scenario: The seed gives waiting pull requests agent results
    When I run the mock data seed
    Then every waiting seeded pull request should have a result from each of the five agents
    And the results should include "Fast-track", "Light review" and "Human review"
    And at least one should be "Human review" because the Security agent blocked it
    And seeding twice should give the same results without duplicates

  Scenario: Real data is left alone by the seed
    When I run the mock data seed
    Then agent results on pull requests that are not seeded should not be changed

# Technical constraints:
#
# - Agent personas, answer validation, agreement and review level live in
#   domain/review_agents.py, free of Streamlit, Neo4j and HTTP.
# - Requests go through the existing request_completion, so model fallback works as
#   described in openrouter-model-fallback.feature.
# - The diff is read with the existing GitHub client (read-only) and clipped to a fixed
#   length before it is sent to an agent.
# - Agents run one after another, to stay within free-model rate limits.
# - Do not add new dependencies. Update .env.example with OPENROUTER_REVIEW_AGENT_MODELS.
