from uuid import uuid4

from app.conversation import append_turn, get_history
from app.router.graph import route_question
from app.schemas.chat import ChatRequest, ChatResponse


def run_chat(request: ChatRequest) -> ChatResponse:
    """Answer one chat message, persisting the turn under the (possibly new) session."""
    session_id = request.session_id or str(uuid4())
    history = get_history(session_id)

    result = route_question(request.message, history=history)

    append_turn(session_id, "user", request.message)
    append_turn(session_id, "assistant", result["answer"])

    return ChatResponse(
        answer=result["answer"],
        sources=result["sources"],
        session_id=session_id,
    )
