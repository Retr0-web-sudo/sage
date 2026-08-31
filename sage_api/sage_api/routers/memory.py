from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from typing import Optional
import httpx
from sage_api.auth import require_sage_key
from sage_api.hindsight_client import get_client

router = APIRouter(prefix="/v1/memory", tags=["memory"], dependencies=[Depends(require_sage_key)])

class RetainRequest(BaseModel):
    bank_id: str
    content: str
    metadata: Optional[dict] = None

class RecallRequest(BaseModel):
    bank_id: str
    query: str
    limit: int = 10

class ReflectRequest(BaseModel):
    bank_id: str
    query: str
    budget: str = "low"

@router.post("/retain")
def retain(req: RetainRequest):
    try:
        result = get_client().retain(req.bank_id, req.content, req.metadata)
        return {"stored": True, "result": result}
    except httpx.HTTPStatusError as e:
        raise HTTPException(status_code=502, detail=f"hindsight: {e.response.text[:500]}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/recall")
def recall(req: RecallRequest):
    try:
        results = get_client().recall(req.bank_id, req.query, req.limit)
        return {"results": results}
    except httpx.HTTPStatusError as e:
        raise HTTPException(status_code=502, detail=f"hindsight: {e.response.text[:500]}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/reflect")
def reflect(req: ReflectRequest):
    try:
        answer = get_client().reflect(req.bank_id, req.query, req.budget)
        return {"answer": answer}
    except httpx.HTTPStatusError as e:
        raise HTTPException(status_code=502, detail=f"hindsight: {e.response.text[:500]}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
