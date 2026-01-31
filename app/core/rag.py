from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnableParallel, RunnableLambda
from langchain_core.messages import HumanMessage, AIMessage
from app.core.database import get_vector_store

def _format_chat_history(chat_history):
    """Convert chat history list to formatted string."""
    if not chat_history:
        return ""
    
    formatted = []
    for msg in chat_history:
        role = "User" if msg.get("role") == "user" else "Assistant"
        formatted.append(f"{role}: {msg.get('content', '')}")
    
    return "\n".join(formatted)

def get_rag_chain():  
    llm = ChatOpenAI(model="gpt-5.2")
    vector_store = get_vector_store()
    retriever = vector_store.as_retriever()
               
    prompt = ChatPromptTemplate.from_messages([
        ("system", """Answer the user's question using only the provided context. 
        
If there is previous conversation history, consider it for context but base your answer on the provided documents.

Previous conversation:
{chat_history}

Current context from documents:
{context}"""),
        ("human", "{input}"),
    ])
      
    def format_docs(docs):
        return "\n\n".join(doc.page_content for doc in docs)
    
    rag_chain = (
        RunnableParallel(
            context = (lambda x: x["input"]) | retriever | format_docs,
            input = lambda x: x["input"],
            chat_history = lambda x: _format_chat_history(x.get("chat_history", []))
        )
        | prompt
        | llm
        | StrOutputParser()
    )
    
    return rag_chain