from decimal import Decimal

from fastapi import Depends, FastAPI, Response

from api.dependencies import (
    get_add_purchases_and_run_accrual_cycle_use_case,
)
from application.add_purchases_and_run_accrual_cycle_use_case import (
    AddPurchasesAndRunAccrualCycleUseCase,
)
from application.dto.purchase_dto import (
    RecastRequest,
    RecastResponse,
)
from application.dto.purchase_mapper import (
    to_domain,
    to_response,
)
from application.recast_service import RecastService
from infrastructure.numpy_dask_distribution import (
    NumpyDaskDistributionCalculator,
)

app = FastAPI()

service = RecastService(
    calculator=NumpyDaskDistributionCalculator(),
    scale_factor=Decimal("0.1"),
    max_percentage=Decimal("0.25"),
)


@app.post("/recast", response_model=RecastResponse)
def recast_values(data: RecastRequest):

    purchases = [to_domain(item, data.store_id) for item in data.items]

    result = service.execute(purchases)

    return RecastResponse(items=[to_response(item) for item in result])


@app.post("/purchases", status_code=204)
def add_purchases(
    data: RecastRequest,
    use_case: AddPurchasesAndRunAccrualCycleUseCase = Depends(  # noqa: B008
        get_add_purchases_and_run_accrual_cycle_use_case
    ),
):
    purchases = [to_domain(item, data.store_id) for item in data.items]

    use_case.execute(
        store_id=data.store_id,
        purchases=purchases,
    )

    return Response(status_code=204)
