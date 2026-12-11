Feature: Review bottlenecks

  As a project manager
  I want to see which pull requests are waiting for review and which reviewers have a long queue
  So that I can find and remove the bottlenecks in the review process

  # A pull request is waiting when it is open, not a draft, and has no review outcome
  # ([APPROVED] or [CHANGES_REQUESTED]) yet. Waiting time is measured from the creation
  # of the pull request, because no "ready for review" time is stored.
  # A waiting pull request is stuck when it has waited longer than the stuck limit.
  # The limit is set with the environment variable STUCK_PR_HOURS (default 48).
  # Everything is calculated from data already synced into Neo4j. No GitHub calls.
  # The figures describe the current state, so the 14-day time window does not apply.

  Background:
    Given the project manager is authenticated
    And the application is connected to Neo4j
    And Neo4j contains developers and pull requests

  # Waiting pull requests

  Scenario: Show how long each pull request has waited
    Given an open pull request without a review outcome was created 30 hours ago
    When I open the dashboard
    Then the bottleneck section should list the pull request
    And its waiting time should be displayed in hours or days

  Scenario: The longest waiting pull request is listed first
    Given several pull requests are waiting
    When I open the dashboard
    Then they should be listed with the longest waiting time first

  Scenario: Reviewed pull requests are not waiting
    Given an open pull request has an approval or a request for changes
    When I open the dashboard
    Then it should not be listed as waiting

  Scenario: Drafts, merged and closed pull requests are not waiting
    Given pull requests that are drafts, merged or closed
    When I open the dashboard
    Then none of them should be listed as waiting

  Scenario: Count stuck pull requests
    Given the stuck limit is 48 hours
    And a pull request has waited 60 hours
    And another has waited 10 hours
    When I open the dashboard
    Then the "Stuck" card should show 1
    And the waiting table should not have a note column, because the waiting time already shows it

  Scenario: Use the default stuck limit
    Given STUCK_PR_HOURS is not set
    Then the stuck limit should be 48 hours

  Scenario: Reject an invalid stuck limit
    Given STUCK_PR_HOURS is not a positive number
    Then the default of 48 hours should be used

  Scenario: Show the size of each waiting pull request
    Given a waiting pull request has 520 changed lines
    Then the list should show its size, marked "Large" as described in pull-request-size.feature

  Scenario: Show the reviewer for each waiting pull request
    Given a waiting pull request has the reviewer "Peter"
    Then the list should show "Peter" as its reviewer
    And a waiting pull request without a reviewer should be marked "No reviewer"

  # Summary

  Scenario: Show bottleneck figures
    When I open the dashboard
    Then cards should show the number of waiting pull requests, the number of stuck pull requests and the longest waiting time

  Scenario: No waiting pull requests
    Given no pull request is waiting
    When I open the dashboard
    Then a message should state that no pull requests are waiting for review
    And the cards should show zero and "-" for the longest waiting time

  # Reviewer queues

  Scenario: Show the review queue per reviewer as a chart
    Given reviewers have waiting pull requests assigned to them
    When I open the dashboard
    Then each reviewer should be shown as a bar in a chart
    And each bar should be labelled with the number of pull requests waiting for that reviewer
    And the reviewer with the longest queue should be listed first

  Scenario: Show the oldest waiting time per reviewer
    Given a reviewer has several waiting pull requests
    Then the length of the reviewer's bar should be the longest waiting time among them
    And the bar should be labelled with the number of pull requests and that waiting time

  Scenario: Show the stuck limit in the chart
    When I open the dashboard
    Then the chart should show the stuck limit as a line
    And the bars of reviewers with stuck pull requests should cross that line

  Scenario: Show an overloaded reviewer without relying on colour alone
    Given a reviewer has a queue of stuck pull requests
    Then the reviewer's bar should cross the stuck limit line
    So that the meaning does not rely on colour alone

  Scenario: Show the waiting time in the chart in hours
    Given a reviewer's longest waiting pull request has waited 62 hours
    Then the reviewer's bar should be labelled "62h"
    And not in days, so the label matches the hours on the axis and the stuck limit

  # Data and robustness

  Scenario: The data comes from Neo4j
    When I open the dashboard
    Then waiting times should be calculated from the stored creation time of the pull requests
    And the dashboard should not use hardcoded data

  Scenario: Handle a Neo4j failure
    Given Neo4j is unavailable
    When I open the dashboard
    Then one error message should be displayed instead of the bottleneck data
    And no credentials or internal error details should be exposed

# Technical constraints:
#
# - Framework: Streamlit. Use native components (st.metric, st.columns, st.dataframe).
#   The section is placed above the charts on the dashboard.
#   Charts are optional and are decided after the first version is seen.
# - The waiting and stuck rules are plain Python in a new module (bottlenecks.py), with
#   no Streamlit code, so they are unit-tested. Streamlit code only draws.
# - The waiting time in hours is calculated by the query, so the rules take plain numbers
#   and need no clock in the tests.
# - One read-only Neo4j query returns the waiting pull requests with author, reviewer and
#   creation time. Do not change what is stored in Neo4j.
# - STUCK_PR_HOURS is read from the environment, added to .env.example, and falls back
#   to 48 on a missing or invalid value.
# - No automated UI tests. Test the rules, the query and the configuration only.
# - Suggesting actions with the AI agent is not part of this feature. It comes after
#   this one, built on the stuck pull requests found here.
