Feature: Where pull requests wait

  As a project manager
  I want to see which stage of the review process each pull request is in, and where time is spent
  So that I can tell whether pull requests wait for a first review, for rework, for a re-review or for the merge

  # Shown on the Review Desk (review-page.feature), below the review queue, in two
  # sections: "After the first review" and "Where the time went".
  #
  # The waiting list in review-bottlenecks.feature already shows the pull requests
  # waiting for their first review: a pull request disappears from it as soon as it has
  # any review outcome. To avoid showing them twice, "After the first review" only
  # shows the later stages. "Where the time went" covers all stages: it adds up the
  # hours that open and recently merged pull requests spent in each stage during the
  # last 14 days, and cuts off anything earlier.
  # The waiting list itself is not changed.
  #
  # Stages, in the order a pull request normally passes through them:
  #   "Waiting for first review"  from creation until the first review outcome
  #   "In rework"                 from [CHANGES_REQUESTED] until the author marks it ready again
  #   "Waiting for re-review"     from that ready marker until the next review outcome
  #   "Waiting for merge"         from [APPROVED] until the merge
  #
  # The author marks a pull request ready again with a comment that starts with
  # "[READY_FOR_REVIEW]". This simulates GitHub's "re-request review", in the same way
  # [APPROVED] and [CHANGES_REQUESTED] simulate reviews (pull-request-sync.feature).
  # The marker cannot be read from the comment author, because every synced comment is
  # attributed to the assigned reviewer.
  #
  # As in review-bottlenecks.feature, time is counted from the creation of the pull
  # request, because no "ready for review" time is stored for drafts.
  # A review round is one [CHANGES_REQUESTED].
  # Pull requests closed without being merged are left out.
  # Everything is calculated from data already in Neo4j. No GitHub calls.

  Background:
    Given I am authenticated
    And the application is connected to Neo4j

  # Stage rules

  Scenario: A new pull request waits for its first review
    Given an open pull request has no review outcome
    Then its stage should be "Waiting for first review"
    And the time in the stage should count from the creation of the pull request

  Scenario: A request for changes sends the pull request to rework
    Given a pull request received "[CHANGES_REQUESTED]"
    And no "[READY_FOR_REVIEW]" comment came after it
    Then its stage should be "In rework"

  Scenario: The ready marker starts the wait for a re-review
    Given a pull request received "[CHANGES_REQUESTED]"
    And a "[READY_FOR_REVIEW]" comment came after it
    And no review outcome came after the marker
    Then its stage should be "Waiting for re-review"

  Scenario: An approval starts the wait for the merge
    Given an open pull request received "[APPROVED]" as its latest review outcome
    Then its stage should be "Waiting for merge"

  Scenario: An approval without a ready marker ends the rework
    Given a pull request received "[CHANGES_REQUESTED]"
    And it later received "[APPROVED]" without a "[READY_FOR_REVIEW]" comment in between
    Then the time between the two should count as "In rework"
    And the time after the approval should count as "Waiting for merge"

  Scenario: A ready marker without a request for changes is ignored
    Given a pull request is waiting for its first review
    When a "[READY_FOR_REVIEW]" comment is added
    Then its stage should still be "Waiting for first review"

  Scenario: A pull request can go round several times
    Given a pull request received "[CHANGES_REQUESTED]" twice before it was approved
    Then it should have 2 review rounds
    And the time in rework and in re-review should be added up over both rounds

  Scenario: The stages of a merged pull request end at the merge
    Given a pull request has been merged
    Then the time in each of its stages should be counted up to the merge
    And the stages should add up to the time from creation to merge

  Scenario: Pull requests closed without being merged are left out
    Given a pull request was closed without being merged
    Then it should not be shown in any stage

  # After the first review

  Scenario: Show how many open pull requests are in each later stage
    Given open pull requests are in different stages
    When I open the Review Desk
    Then the "After the first review" section should show the number of open pull requests "In rework", "Waiting for re-review" and "Waiting for merge"
    And the longest time a pull request has spent in each of those stages

  Scenario: List the open pull requests after their first review
    When I open the Review Desk
    Then each open pull request in a later stage should be listed with its author, reviewer, stage, time in the stage, number of review rounds and size
    And the pull request that has been in its stage longest should be listed first

  Scenario: Pull requests waiting for their first review are not shown twice
    Given an open pull request is "Waiting for first review"
    When I open the Review Desk
    Then it should be listed in the waiting list of the review bottlenecks
    And it should not be listed or counted in the "After the first review" section

  Scenario: No pull requests after the first review
    Given every open pull request is waiting for its first review
    When I open the Review Desk
    Then a message should state that no open pull requests are past their first review

  Scenario: Mark a pull request that is stuck in a waiting stage
    Given the stuck limit is 48 hours
    And a pull request has been "Waiting for re-review" for 60 hours
    When I open the Review Desk
    Then the pull request should be marked "Stuck" in text

  Scenario: Rework is not marked as stuck
    Given the stuck limit is 48 hours
    And a pull request has been "In rework" for 60 hours
    When I open the Review Desk
    Then the pull request should not be marked "Stuck"
    Because the review process is not waiting for a reviewer

  # Where the time went

  Scenario: Show where the time went in the last 14 days
    Given open pull requests and pull requests merged within the last 14 days
    When I open the Review Desk
    Then each stage should show its share of the hours spent in review during the last 14 days
    And the number of hours in each stage
    And both open and merged pull requests should count

  Scenario: Time before the window is not counted
    Given an open pull request was created 20 days ago
    When I open the Review Desk
    Then only its last 14 days should count in "Where the time went"

  Scenario: A pull request waiting now adds to its stage
    Given an open pull request has been "Waiting for re-review" for 10 hours
    When I open the Review Desk
    Then those 10 hours should count towards "Waiting for re-review"

  Scenario: Name the stage where most time is spent
    Given most of the time in the last 14 days was spent "Waiting for re-review"
    When I open the Review Desk
    Then a sentence should state that most time is spent "Waiting for re-review"

  Scenario: No pull requests in review recently
    Given no pull request was open or merged within the last 14 days
    When I open the Review Desk
    Then a message should state that no pull requests were in review in the last 14 days

  # Seed data

  Scenario: The seed data shows every stage
    When I run the mock data seed
    Then open pull requests should be seeded in every stage
    And some merged pull requests should have one review round and some several
    And the time before the first review should differ between pull requests

  # Robustness

  Scenario: Handle a Neo4j failure
    Given Neo4j is unavailable
    When I open the Review Desk
    Then one error message should be displayed instead of the stage data
    And no credentials or internal error details should be exposed

# Technical constraints:
#
# - The stage rules are plain Python in domain/review_stages.py. They take the creation
#   time, the merge time, the review outcomes and ready markers with their times, and
#   "now" as an argument, so they are tested without a clock or Neo4j.
# - One read-only query in repositories/ returns open and recently merged pull requests
#   with their comments' outcomes and markers. No new nodes or relationships.
# - The ready marker is read from the comment body when the stages are calculated,
#   and is never stored as a review outcome, so queries that count outcomes (approvals,
#   the waiting list) are unchanged and the sync needs no change. interpretation.py
#   recognises it, like the other prefixes.
# - The seed (seed_data.py) gets requests for changes, ready markers and varied review
#   delays. Today every seeded review comes one hour after creation and none asks for
#   changes, so all time would fall in one stage.
# - The window is the application's fixed 14 days (WINDOW_DAYS in domain/time_window.py).
# - STUCK_PR_HOURS is reused from review-bottlenecks.feature.
# - No automated UI tests. Test the stage rules, the query and the seed.
