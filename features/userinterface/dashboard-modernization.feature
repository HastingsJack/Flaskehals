Feature: Modern, easy-to-scan dashboard

  As a project manager
  I want a clean dashboard that shows the key numbers first and details on demand
  So that I can understand the team's status at a glance without scrolling through long, repetitive rows

  # This feature changes layout and presentation only. The figures, filters and
  # charts described in pr-task-status-dashboard.feature and developer-dashboard.feature
  # keep their meaning and data sources.

  Background:
    Given I am authenticated
    And the application is connected to Neo4j
    And Neo4j contains developers, pull requests and tasks

  # Overview first

  Scenario: Show key figures at the top
    When I open the dashboard
    Then a row of summary cards should be displayed above everything else
    And the cards should show the total pull requests, total tasks, open pull requests and pull requests assigned for review
    And each card should have a short label and a large number

  Scenario: Group the dashboard into clear sections
    When I open the dashboard
    Then the page should be divided into the sections "Overview", "Charts" and "Developers"
    And each section should have a visible heading

  Scenario: Place the filters together
    When I open the dashboard
    Then the time window slider and the developer filter should be displayed side by side
    And they should be placed directly above the charts they control

  Scenario: Show charts side by side
    When I open the dashboard on a wide screen
    Then the pull request chart and the task chart should be displayed next to each other
    And on a narrow screen they should stack vertically

  # Developers

  Scenario: Show developers as compact cards
    Given Neo4j contains multiple developers
    When I open the dashboard
    Then each developer should be displayed as a card in a grid
    And each card should show the profile picture, the name and the workload counts
    And the card should be shorter than the current full-width row

  Scenario: Hide secondary details until requested
    When I open the dashboard
    Then the merge statistics and the Neo4j graph should be hidden inside a collapsed "Details" area on each developer card
    And opening the details should show them without leaving the page

  Scenario: Make heavy workload easy to spot
    Given a developer has more open pull requests than the other developers
    When I open the dashboard
    Then that developer's workload should be highlighted with a text label
    And the highlight should not rely on color alone

  Scenario: Sort developers
    When I open the dashboard
    Then I should be able to sort the developers by name, open pull requests, review assignments or assigned tasks
    And the developers should be sorted by name by default

  Scenario: Search for a developer
    Given Neo4j contains multiple developers
    When I type part of a name in the developer search field
    Then only developers whose name contains the text should be displayed
    And the match should ignore upper and lower case

  Scenario: No developer matches the search
    When I search for a name that no developer has
    Then a message should state that no developers match the search
    And the search field should remain available

  # Feedback and states

  Scenario: Show a loading indicator
    When the dashboard data is being retrieved from Neo4j
    Then a loading indicator should be displayed
    And it should disappear when the data is shown

  Scenario: Show a friendly empty state
    Given Neo4j contains no developers
    When I open the dashboard
    Then a message should explain that the GitHub sync must be run first
    And the summary cards should show zero

  Scenario: Show a friendly error state
    Given Neo4j is unavailable
    When I open the dashboard
    Then one clear error message should be displayed in place of the data
    And no credentials or internal error details should be exposed

  Scenario: Explain unclear figures
    When I hover over the help icon of a summary card or chart
    Then a short explanation of how the figure is calculated should be displayed

  # Consistency and accessibility

  Scenario: Keep the existing color scheme
    When I open the dashboard
    Then the cards, charts and sections should follow the blue and white color scheme
    And text should meet a minimum contrast ratio of 4.5:1

  Scenario: Keep the data unchanged
    Given the same data in Neo4j
    When I compare the modernized dashboard with the previous one
    Then every figure should have the same value as before

# Technical constraints:
#
# - Framework: Streamlit
# - Use Streamlit's native components only: st.columns, st.container(border=True),
#   st.metric, st.tabs or st.expander, st.spinner, st.text_input, st.selectbox
#   or st.segmented_control.
# - Do not add custom CSS beyond the single gradient rule from ui-color-scheme.
# - Do not add new dependencies.
# - Sorting and searching are done in Python on the developers already loaded.
#   They do not trigger extra Neo4j queries.
# - Business logic (sorting, filtering, highlighting rule) lives outside Streamlit
#   code and is unit-testable. Streamlit code only renders.
# - The workload highlight rule must be deterministic and simple, for example
#   "the developer with the highest open pull request count, if greater than zero".
# - Do not change the Neo4j queries, data model or chart figures.
# - Do not add pages beyond Dashboard, New task and Tasks.
# - No automated UI tests. Only the plain-Python logic (sorting, searching,
#   highlighting) is tested, in tests/test_dashboard_view.py.
