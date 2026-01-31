"""
Pydantic schemas for chat endpoints with session and history support.
"""
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime


# ============= Chat Request/Response =============

class ChatRequest(BaseModel):
    question: str = Field(..., description="User's question for the RAG system")
    session_id: Optional[int] = Field(None, description="Existing chat session ID (creates new if not provided)")
    document_id: Optional[int] = Field(None, description="Optional: Link to specific document")


class ChatResponse(BaseModel):
    answer: str = Field(..., description="AI-generated answer")
    session_id: int = Field(..., description="Chat session ID for history tracking")
    message_id: int = Field(..., description="ID of this message")
    created_at: datetime
    
    class Config:
        from_attributes = True


# ============= Chat Session Management =============

class ChatSessionCreate(BaseModel):
    title: Optional[str] = Field(None, max_length=200, description="Optional session title")
    document_id: Optional[int] = Field(None, description="Link session to a specific document")


class ChatSessionResponse(BaseModel):
    id: int
    session_id: str
    user_id: int
    document_id: Optional[int]
    title: str
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class ChatSessionWithMessages(ChatSessionResponse):
    messages: List['ChatMessageResponse'] = []



class ChatMessageResponse(BaseModel):
    id: int
    session_id: int
    role: str  # 'user' or 'assistant'
    content: str
    timestamp: datetime
    
    class Config:
        from_attributes = True



class ChatHistoryResponse(BaseModel):
    sessions: List[ChatSessionResponse]
    total: int

ChatSessionWithMessages.model_rebuild()