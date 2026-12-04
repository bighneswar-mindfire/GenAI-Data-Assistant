from fastapi import APIRouter, Depends

from app.chat_service import run_chat
from app.rate_limit import rate_limit
from app.schemas.chat import ChatRequest, ChatResponse

router = APIRouter(tags=["chat"])


@router.post("/chat", response_model=ChatResponse, dependencies=[Depends(rate_limit)])
def chat(request: ChatRequest):
    return run_chat(request)
