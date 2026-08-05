# api/main.py

from decimal import Decimal

from fastapi import FastAPI

from application.dto.participant_dto import (
    RecastRequest,
    RecastResponse,
)
from application.dto.participant_mapper import (
    to_domain,
    to_response,
)
from application.recast_service import RecastService
from infrastructure.numpy_dask_distribution import (
    NumpyDaskDistributionCalculator,
)

app = FastAPI()


calculator = NumpyDaskDistributionCalculator()


service = RecastService(
    calculator=calculator,
    scale_factor=Decimal("0.1"),
    max_percentage=Decimal("0.25"),
)


@app.post("/recast", response_model=RecastResponse)
def recast_values(data: RecastRequest):

    participants = [to_domain(item) for item in data.items]

    result = service.execute(participants)

    return RecastResponse(items=[to_response(item) for item in result])
