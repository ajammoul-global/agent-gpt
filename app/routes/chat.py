"""
Enhanced chat routes with authentication, session management, and chat history.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List
from datetime import datetime

from app.core.rag import get_rag_chain
from app.models.model import User, ChatSession, ChatMessage, Media
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ChatSessionCreate,
    ChatSessionResponse,
    ChatSessionWithMessages,
    ChatHistoryResponse
)
from app.dependencies import get_current_user, get_db

router = APIRouter(prefix="/chat", tags=["Chat"])


@router.post("/", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Send a message to the RAG system and get an AI-generated response.
    
    - **question**: Your question or message
    - **session_id**: (Optional) Continue an existing chat session
    - **document_id**: (Optional) Limit search to a specific document
    
    Requires authentication. Creates or continues a chat session and stores the conversation history.
    """
    
    # Get or create chat session
    if request.session_id is not None and request.session_id > 0:
        
        session = db.query(ChatSession).filter(
            ChatSession.id == request.session_id,
            ChatSession.user_id == current_user.id
        ).first()
        
        if not session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Chat session {request.session_id} not found or does not belong to you"
            )
    else:
        # Create new session
        session = ChatSession(
            user_id=current_user.id,
            document_id=request.document_id,
            title=request.question[:100] if len(request.question) > 100 else request.question
        )
        db.add(session)
        db.commit()
        db.refresh(session)
    
    # Verify document access if specified
    if request.document_id:
        document = db.query(Media).filter(
            Media.id == request.document_id,
            Media.user_id == current_user.id
        ).first()
        
        if not document:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found or access denied"
            )
    
    # Save user message to database
    user_message = ChatMessage(
        session_id=session.id,
        role="user",
        content=request.question
    )
    db.add(user_message)
    db.commit()
    
    try:
        # Get previous messages from this session for context
        previous_messages = db.query(ChatMessage).filter(
            ChatMessage.session_id == session.id
        ).order_by(ChatMessage.timestamp.asc()).all()
        
        # Format conversation history
        chat_history = []
        for msg in previous_messages[:-1]:  # Exclude the user message we just added
            chat_history.append({
                "role": msg.role,
                "content": msg.content
            })
        
        # Get RAG chain and generate response
        chain = get_rag_chain()
        answer = chain.invoke({
            "input": request.question,
            "chat_history": chat_history
        })
        
        # Save assistant response to database
        assistant_message = ChatMessage(
            session_id=session.id,
            role="assistant",
            content=answer
        )
        db.add(assistant_message)
        
        # Update session timestamp
        session.updated_at = datetime.utcnow()
        
        db.commit()
        db.refresh(assistant_message)
        
        return ChatResponse(
            answer=answer,
            session_id=session.id,
            message_id=assistant_message.id,
            created_at=assistant_message.timestamp
        )
        
    except Exception as e:
        # Rollback on error
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error generating response: {str(e)}"
        )


@router.post("/sessions", response_model=ChatSessionResponse, status_code=status.HTTP_201_CREATED)
async def create_session(
    session_data: ChatSessionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Create a new chat session.
    
    - **title**: (Optional) Custom title for the session
    - **document_id**: (Optional) Link session to a specific document
    """
    # Verify document exists if provided
    if session_data.document_id:
        document = db.query(Media).filter(
            Media.id == session_data.document_id,
            Media.user_id == current_user.id
        ).first()
        
        if not document:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found"
            )
    
    # Create session
    new_session = ChatSession(
        user_id=current_user.id,
        document_id=session_data.document_id,
        title=session_data.title or "New Chat"
    )
    
    db.add(new_session)
    db.commit()
    db.refresh(new_session)
    
    return new_session


@router.get("/sessions", response_model=ChatHistoryResponse)
async def get_chat_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    limit: int = 50,
    offset: int = 0
):
    """
    Get all chat sessions for the current user.
    
    - **limit**: Maximum number of sessions to return (default 50)
    - **offset**: Number of sessions to skip (for pagination)
    """
    # Get total count
    total = db.query(ChatSession).filter(
        ChatSession.user_id == current_user.id
    ).count()
    
    # Get sessions ordered by most recent first
    sessions = db.query(ChatSession).filter(
        ChatSession.user_id == current_user.id
    ).order_by(
        ChatSession.updated_at.desc()
    ).limit(limit).offset(offset).all()
    
    return ChatHistoryResponse(
        sessions=sessions,
        total=total
    )


@router.get("/sessions/{session_id}", response_model=ChatSessionWithMessages)
async def get_session_with_messages(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get a specific chat session with full message history.
    
    - **session_id**: ID of the chat session
    """
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_id == current_user.id
    ).first()
    
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat session not found"
        )
    
    # Get all messages for this session ordered chronologically
    messages = db.query(ChatMessage).filter(
        ChatMessage.session_id == session_id
    ).order_by(ChatMessage.timestamp.asc()).all()
    
    return ChatSessionWithMessages(
        id=session.id,
        session_id=session.session_id,
        user_id=session.user_id,
        document_id=session.document_id,
        title=session.title,
        created_at=session.created_at,
        updated_at=session.updated_at,
        messages=messages
    )


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Delete a chat session and all its messages.
    
    - **session_id**: ID of the chat session to delete
    """
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_id == current_user.id
    ).first()
    
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat session not found"
        )
    
    # Delete all messages in the session (cascade should handle this automatically)
    db.query(ChatMessage).filter(ChatMessage.session_id == session_id).delete()
    
    # Delete the session
    db.delete(session)
    db.commit()
    
    return None


@router.patch("/sessions/{session_id}/title", response_model=ChatSessionResponse)
async def update_session_title(
    session_id: int,
    title: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Update the title of a chat session.
    
    - **session_id**: ID of the chat session
    - **title**: New title for the session
    """
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_id == current_user.id
    ).first()
    
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat session not found"
        )
    
    session.title = title[:200]  # Limit to 200 chars
    session.updated_at = datetime.utcnow()
    
    db.commit()
    db.refresh(session)
    
    return session