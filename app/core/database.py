"""
Database configuration with SQLAlchemy ORM and PGVector for embeddings.
"""
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from langchain_postgres import PGVector
from langchain_openai import OpenAIEmbeddings

# Database URL from environment
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@db:5432/rag_db")

# ============= SQLAlchemy Setup =============

# Create SQLAlchemy engine
engine = create_engine(DATABASE_URL)

# Create SessionLocal class for database sessions
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    """
    Dependency function to get database session.
    
    Yields:
        Database session that automatically closes after use.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ============= PGVector Setup =============

def get_vector_store():
    """
    Initialize and return PGVector store for document embeddings.
    
    Returns:
        PGVector instance configured with OpenAI embeddings.
    """
    embeddings = OpenAIEmbeddings(model="text-embedding-3-small")
    
    return PGVector(
        connection=DATABASE_URL,
        embeddings=embeddings,
        collection_name="research_docs",
        use_jsonb=True,
    )



def init_db():
    """
    Initialize database tables.
    Call this function to create all tables defined in models.
    """
    from app.models.model import Base
    Base.metadata.create_all(bind=engine)


if __name__ == "__main__":
    # Run this to create tables
    print("Initializing database...")
    init_db()
    print("Database tables created successfully!")