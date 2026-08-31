from fastapi import APIRouter, Depends
from sage_api.auth import require_sage_key

router = APIRouter(prefix="/v1", tags=["identity"], dependencies=[Depends(require_sage_key)])

@router.get("/whoami")
def whoami():
    return {"identity": "ceaser"}
