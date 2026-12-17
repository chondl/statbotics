"""A row's stored answer (interfaces, section 4). Skeleton of step 0; unit P1 builds it."""

from src.db.models.main import Model


def answer_json(model: Model) -> str:
    """The bytes the server's route answers for this one row, as text: the model's
    ``to_dict()`` serialised as FastAPI's ``JSONResponse`` of the server's version
    serialises a route's answer."""
    raise NotImplementedError("not built")
