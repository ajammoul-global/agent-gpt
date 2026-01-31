from datetime import datetime
import uuid
from sqlalchemy import Boolean, Column, DateTime, String, ForeignKey, Integer, UUID, Text
from sqlalchemy.dialects.postgresql import JSON, JSONB
from sqlalchemy.orm import declarative_base, relationship
from pgvector.sqlalchemy import Vector 

Base = declarative_base()

class LangchainCollection(Base):
    __tablename__ = 'langchain_pg_collection'
    uuid          = Column(UUID(as_uuid=True), primary_key=True)
    name          = Column(String, nullable=True)
    cmetadata     = Column(JSON, nullable=True)
    embeddings    = relationship("LangchainEmbedding", back_populates="collection", cascade="all, delete")

class LangchainEmbedding(Base):
    __tablename__ = 'langchain_pg_embedding'
    id            = Column(UUID(as_uuid=True), primary_key=True)
    collection_id = Column(UUID(as_uuid=True), ForeignKey('langchain_pg_collection.uuid', ondelete='CASCADE'))
    embedding     = Column(Vector(1536))
    document      = Column(String, nullable=True)
    cmetadata     = Column(JSONB, nullable=True)
    custom_id     = Column(String, nullable=True)
    collection    = relationship("LangchainCollection", back_populates="embeddings")

class User(Base):
    __tablename__   = "users"
    id              = Column(Integer, primary_key=True, index=True)
    username        = Column(String, unique=True, index=True, nullable=False)
    email           = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    is_active       = Column(Boolean, default=True)
    created_at      = Column(DateTime, default=datetime.utcnow)
    documents       = relationship("Media", back_populates="user")
    chat_sessions   = relationship("ChatSession", back_populates="user")

class Media(Base):
    __tablename__ = "documents"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    collection_id = Column(UUID(as_uuid=True), ForeignKey('langchain_pg_collection.uuid', ondelete='CASCADE'), nullable=False)
    filename = Column(String, nullable=False)
    file_path = Column(String, nullable=False)
    upload_date = Column(DateTime, default=datetime.utcnow)
    user = relationship("User", back_populates="documents")
    collection = relationship("LangchainCollection")
    chat_sessions = relationship("ChatSession", back_populates="document")

class ChatSession(Base):
    __tablename__ = "chat_sessions"
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String, unique=True, index=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    title = Column(String, default="New Chat")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    user = relationship("User", back_populates="chat_sessions")
    document = relationship("Media", back_populates="chat_sessions")
    messages = relationship("ChatMessage", back_populates="session", cascade="all, delete-orphan")

class ChatMessage(Base):
    __tablename__ = "chat_messages"
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False)
    role = Column(String, nullable=False)  
    content = Column(Text, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow)
    session = relationship("ChatSession", back_populates="messages")