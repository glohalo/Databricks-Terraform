"""Databricks inference adapter and vector checks."""

import math


def validate_vector(vector: list[float]) -> None:
    """Reject unusable model output before replacing an existing result."""
    if not vector or not all(math.isfinite(x) for x in vector) or not any(vector):
        raise ValueError("Expected a nonzero vector of finite numbers.")


def predict_databricks(endpoint: str, text: str) -> list[float]:
    """Use the SDK supplied by the Databricks runtime for one model request."""
    from databricks.sdk import WorkspaceClient

    response = WorkspaceClient().serving_endpoints.query(name=endpoint, input=[text])
    if not response.data or len(response.data) != 1 or not response.data[0].embedding:
        raise ValueError("Expected exactly one document embedding.")
    return response.data[0].embedding
