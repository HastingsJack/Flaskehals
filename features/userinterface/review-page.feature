Feature: Separate review page

  As a project manager
  I want the review work on its own page, apart from the developer overview
  So that I can find stuck pull requests and act on them without scrolling past the developer cards

  # Changes page-navigation.feature: the pages become "Developers", "Review Desk",
  # "New task" and "Tasks". "Review Desk" is the working name for the new page.
  # The old "Dashboard" page is renamed "Developers" and keeps the status charts and
  # the developer cards (dashboard-overview-visuals.feature, developer-dashboard.feature).
  # Moved to the new page without changing their behaviour:
  #   - the "Sync now" button (sync-now-button.feature)
  #   - the "Review bottlenecks" section: the waiting-for-review list and the
  #     review queue per reviewer (review-bottlenecks.feature, stuck-pr-suggestions.feature)
  #   - the reviewer chat (reviewer-chat.feature)
  # Where those features say "dashboard", they now mean the "Review Desk" page.

  Background:
    Given I am authenticated
    And the application is connected to Neo4j

  # Navigation

  Scenario: The menu lists the new page
    When I open the application
    Then the navigation menu should list "Developers", "Review Desk", "New task" and "Tasks"
    And no page named "Dashboard" should be listed

  Scenario: The Developers page is still the default page
    When I open the application without a page in the address
    Then the "Developers" page should be shown
    And "Developers" should be marked as the current page in the menu

  Scenario: Each page has its own address
    When I open the address of the "Review Desk" page directly
    Then the "Review Desk" page should be shown
    And the address should be "review-desk"

  # Review Desk content

  Scenario: The Review Desk shows the review tools in order
    When I open the "Review Desk" page
    Then the "Sync now" button should be displayed at the top
    And the "Review bottlenecks" section should be displayed below it
    And the "Waiting for review" list, the reviewer chat and the "Review queue per reviewer" should be inside that section, in that order
    And the "After the first review" and "Where the time went" sections should be displayed below the review queue (review-stages.feature)

  Scenario: The Developers page no longer shows the review tools
    When I open the "Developers" page
    Then no "Sync now" button should be displayed
    And no "Review bottlenecks" section should be displayed
    And no reviewer chat should be displayed
    And the status charts and the developer cards should still be displayed

  # Behaviour that must keep working

  Scenario: Sync now refreshes the data on the Review Desk
    Given GitHub is configured
    When I press "Sync now" on the "Review Desk" page
    Then the pull requests should be synchronised as described in sync-now-button.feature
    And the waiting list and the review queue should show the new data

  Scenario: Sync now is disabled without GitHub configuration
    Given GITHUB_TOKEN or GITHUB_REPOSITORY is missing
    When I open the "Review Desk" page
    Then the "Sync now" button should be disabled
    And its help text should say that GITHUB_TOKEN and GITHUB_REPOSITORY are needed

  Scenario: The reviewer chat keeps its conversation between pages
    Given I have started a conversation in the reviewer chat
    When I open the "Tasks" page and return to the "Review Desk"
    Then my conversation should still be displayed

  Scenario: Changing a reviewer from the chat updates the page
    Given a reviewer change was confirmed in the reviewer chat
    Then the waiting list and the review queue should show the new reviewer straight away

  Scenario: The developer cards show data from the last sync
    Given I pressed "Sync now" on the "Review Desk" page
    When I open the "Developers" page
    Then the developer cards and charts should show the synchronised data

  Scenario: Neo4j fails on the Review Desk
    Given Neo4j is unavailable
    When I open the "Review Desk" page
    Then an error message should be displayed without internal details
    And the other pages should still open

  Scenario: The Review Desk requires authentication
    Given I have not authenticated
    When I open the address of the "Review Desk" page directly
    Then I should see the login page
    And no page content should be shown

# Technical constraints:
#
# - Use the existing st.navigation and st.Page list in build_pages (one definition
#   of titles and URL paths). Add one page; rename "Dashboard" to "Developers".
# - Move rendering, do not change the logic of the sync button, bottlenecks or chat.
# - The developer filter stays with the charts on the Developers page.
# - Do not add new dependencies.
# - Update the tests and the "dashboard" wording in the features listed above.
