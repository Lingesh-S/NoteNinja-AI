"""The JSON report: the complete Review, for tools such as the eval harness and the review UI."""

from noteninja.domain import Review


def render_json(review: Review) -> str:
    """The review as indented JSON. It carries `schema_version` so readers can check it."""
    return review.model_dump_json(indent=2)


def load_review(text: str) -> Review:
    """Read a review written by `render_json`."""
    return Review.model_validate_json(text)
