"""Errors whose message is safe to show the user."""


class DataStoreError(Exception):
    """Neo4j is missing, unreachable or failed. The message is safe to show."""


class ReviewerReassignmentError(DataStoreError):
    """The reviewer could not be changed. The message is safe to show."""


class OpenRouterError(Exception):
    """An OpenRouter request failed. The message is safe to show."""


class SpecificationError(OpenRouterError):
    """A specification could not be generated. The message is safe to show."""
