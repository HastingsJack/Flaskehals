Feature: Sync now button

  As a project manager
  I want to refresh the dashboard from GitHub with one button
  So that pull requests I changed or closed on GitHub show correctly without using the command line

  # The button runs the same synchronisation as "flaskehals-sync" (pull-request-sync.feature).
  # It only reads from GitHub. It is pressed by hand: nothing syncs automatically, so the
  # dashboard shows the data of the last synchronisation until the button is pressed.

  Background:
    Given the project manager is authenticated
    And the application is connected to Neo4j

  Scenario: Show the button on the dashboard
    When I open the dashboard
    Then a "Sync now" button should be displayed above the dashboard content

  Scenario: Synchronise with GitHub
    Given GitHub is configured
    When I press "Sync now"
    Then the pull requests and comments should be synchronised from GitHub into Neo4j
    And a message should state how many pull requests and comments were synchronised

  Scenario: The dashboard shows the new data
    Given a pull request was closed on GitHub since the last synchronisation
    When I press "Sync now"
    Then the dashboard should show the pull request as closed
    And it should no longer be listed as waiting for review

  Scenario: A pull request that was missing appears
    Given a pull request exists on GitHub but is not in Neo4j
    When I press "Sync now"
    Then the pull request should be stored and shown on the dashboard

  Scenario: Show progress
    When I press "Sync now"
    Then a loading indicator should be displayed until the synchronisation is done

  Scenario: Demo data is not changed
    Given Neo4j contains seeded demo pull requests
    When I press "Sync now"
    Then the seeded pull requests should be unchanged

  Scenario: GitHub is not configured
    Given GITHUB_TOKEN or GITHUB_REPOSITORY is missing
    When I open the dashboard
    Then the "Sync now" button should be disabled
    And its help text should say that GITHUB_TOKEN and GITHUB_REPOSITORY are needed

  Scenario: GitHub fails
    Given GitHub returns an error or a rate limit
    When I press "Sync now"
    Then an error message should be displayed
    And Neo4j should not have been changed
    And the token should not be shown

  Scenario: Neo4j fails
    Given Neo4j is unavailable
    When I press "Sync now"
    Then an error message should be displayed without internal details

# Technical constraints:
#
# - Framework: Streamlit. st.button, st.spinner, no new dependencies.
# - Reuse sync() from sync.py. Do not copy its logic.
# - GitHub access stays read-only and uses the existing token.
# - Do not add an automatic or timed sync.
# - No automated UI tests. Test the function that runs the sync, with a fake GitHub.
