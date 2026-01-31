"""
Enhanced document management routes with authentication and user isolation.
"""
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
from sqlalchemy.orm import Session
from typing import List
import os
import shutil
import uuid

from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.core.database import get_db, get_vector_store
from app.models.model import User, Media, LangchainCollection
from app.schemas.docs import DocumentResponse, DocumentUploadResponse, DocumentListResponse
from app.dependencies import get_current_user

router = APIRouter(prefix="/documents", tags=["Documents"])

# Directory to store uploaded PDFs
UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)


@router.post("/upload", response_model=DocumentUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Upload a PDF document for RAG processing.
    
    - **file**: PDF file to upload
    
    The document will be:
    1. Saved to disk with unique filename
    2. Parsed and split into chunks
    3. Embedded and stored in the vector database
    4. Linked to your user account
    """
    # Validate file type
    if not file.filename.endswith('.pdf'):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files are supported"
        )
    
    # Generate unique filename to avoid collisions
    unique_filename = f"{uuid.uuid4()}_{file.filename}"
    file_path = os.path.join(UPLOAD_DIR, unique_filename)
    
    try:
        # Save uploaded file
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        # Load and split PDF
        loader = PyPDFLoader(file_path)
        docs = loader.load()
        
        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=1000,
            chunk_overlap=100
        )
        splits = text_splitter.split_documents(docs)
        
        # Create a unique collection for this document if needed
        # or add metadata to track user and document
        for split in splits:
            split.metadata["user_id"] = str(current_user.id)
            split.metadata["filename"] = file.filename
            split.metadata["source"] = file_path
        
        # Store in vector database
        vector_store = get_vector_store()
        vector_ids = vector_store.add_documents(splits)
        
        # Get the collection UUID (PGVector creates this automatically)
        # We'll need to query the collection to get its UUID
        collection = db.query(LangchainCollection).filter(
            LangchainCollection.name == "research_docs"
        ).first()
        
        if not collection:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Vector store collection not found"
            )
        
        # Save document metadata to database
        document = Media(
            user_id=current_user.id,
            collection_id=collection.uuid,
            filename=file.filename,
            file_path=file_path
        )
        
        db.add(document)
        db.commit()
        db.refresh(document)
        
        return DocumentUploadResponse(
            id=document.id,
            filename=document.filename,
            chunk_count=len(splits),
            upload_date=document.upload_date,
            message=f"Successfully indexed {len(splits)} chunks from {file.filename}"
        )
        
    except Exception as e:
        # Clean up file on error
        if os.path.exists(file_path):
            os.remove(file_path)
        
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error processing document: {str(e)}"
        )


@router.get("/list", response_model=DocumentListResponse)
async def list_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    List all documents uploaded by the current user.
    
    Returns a list of document metadata including filename and upload date.
    """
    documents = db.query(Media).filter(
        Media.user_id == current_user.id
    ).order_by(Media.upload_date.desc()).all()
    
    return DocumentListResponse(
        documents=documents,
        total=len(documents)
    )


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get details about a specific document.
    
    - **document_id**: ID of the document
    """
    document = db.query(Media).filter(
        Media.id == document_id,
        Media.user_id == current_user.id
    ).first()
    
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found"
        )
    
    return document


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Delete a document and its embeddings.
    
    - **document_id**: ID of the document to delete
    
    This will:
    1. Remove the document from the database
    2. Delete the physical file
    3. Remove embeddings from the vector store (metadata filter)
    """
    document = db.query(Media).filter(
        Media.id == document_id,
        Media.user_id == current_user.id
    ).first()
    
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found"
        )
    
    # Delete physical file
    if os.path.exists(document.file_path):
        try:
            os.remove(document.file_path)
        except Exception as e:
            print(f"Warning: Could not delete file {document.file_path}: {e}")
    
    # Delete embeddings from vector store
    try:
        vector_store = get_vector_store()
        # PGVector delete by filter (if supported)
        # Note: This may need adjustment based on your PGVector version
        vector_store.delete(filter={"source": document.file_path})
    except Exception as e:
        print(f"Warning: Could not delete embeddings: {e}")
    
    # Delete from database (cascade handles related chat sessions)
    db.delete(document)
    db.commit()
    
    return None