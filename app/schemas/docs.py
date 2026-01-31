"""
Pydantic schemas for document management endpoints.
"""
from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional


class DocumentResponse(BaseModel):
    """Schema for document metadata in responses."""
    id: int
    user_id: int
    filename: str
    file_path: str
    upload_date: datetime
    
    class Config:
        from_attributes = True


class DocumentUploadResponse(BaseModel):
    """Extended schema for document upload response with additional message."""
    id: int
    filename: str
    chunk_count: int
    upload_date: datetime
    message: str = Field(..., description="Upload status message")


class DocumentListResponse(BaseModel):
    """Schema for listing documents."""
    documents: list[DocumentResponse]
    total: int