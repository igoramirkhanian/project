# api/main.py

from decimal import Decimal

from fastapi import FastAPI
from pydantic import BaseModel

from application.recast_service import RecastService
from infrastructure.numpy_dask_distribution import NumpyDaskDistributionCalculator

app = FastAPI()


calculator = NumpyDaskDistributionCalculator()


service = RecastService(
    calculator=calculator, scale_factor=Decimal("0.1"), max_percentage=Decimal("0.25")
)


class InputData(BaseModel):
    main_list: list[float]


class OutputData(BaseModel):
    result: list[float]


@app.post("/recast", response_model=OutputData)
def recast_values(data: InputData):

    result = service.execute(data.main_list)

    return OutputData(result=result)
