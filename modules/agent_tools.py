"""
Agent Tools Module
Provides utility functions for conversation history and appointments.
Integrates with MongoDB and Pinecone for full RAG capabilities.
"""
from typing import List, Dict, Any, Optional
from datetime import datetime
from .mongodb import (
    get_userid_by_phone, 
    get_chat_history, 
    set_chat_history,
    book_appointment,
    add_transcript,
    create_session,
    get_active_session,
    end_session,
    get_user_by_phone,
    add_user
)
from .vector_store import query_similar


def get_history(user_phone: str) -> Optional[Dict[str, Any]]:
    """
    Retrieves the chat history for a specific user by phone number.
    
    Args:
        user_phone: User's phone number
    
    Returns:
        Chat history dictionary or None if not found
    """
    try:
        user_id = get_userid_by_phone(user_phone)
        if not user_id:
            return None
        return get_chat_history(user_id)
    except Exception as e:
        print(f"Error getting history: {e}")
        return None


def set_history(user_phone: str, message_data: List[Dict[str, str]]) -> bool:
    """
    Creates a new chat history record or updates an existing one for a user.
    
    Args:
        user_phone: User's phone number
        message_data: List of message dictionaries with 'role' and 'content'
    
    Returns:
        True if successful, False otherwise
    """
    try:
        user_id = get_userid_by_phone(user_phone)
        if not user_id:
            return False
        set_chat_history(user_id, message_data)
        return True
    except Exception as e:
        print(f"Error setting history: {e}")
        return False


def booking(user_phone: str, location: str, appointment_time: str) -> bool:
    """
    Books an appointment for a user.
    
    Args:
        user_phone: User's phone number
        location: Appointment location
        appointment_time: Appointment time
    
    Returns:
        True if successful, False otherwise
    """
    try:
        user_id = get_userid_by_phone(user_phone)
        if not user_id:
            return False
        
        appointment_data = {
            "user_id": user_id,
            "location": location,
            "date": datetime.utcnow(),
            "status": "pending",
            "appointment_time": appointment_time,
            "created_at": datetime.utcnow()
        }
        
        result = book_appointment(user_id, appointment_data)
        return result is not None
    except Exception as e:
        print(f"Error booking appointment: {e}")
        return False


def get_or_create_session(user_phone: str, call_sid: Optional[str] = None) -> Optional[str]:
    """
    Get active session or create new one for a user.
    
    Args:
        user_phone: User's phone number
        call_sid: Twilio call SID
    
    Returns:
        Session ID or None on error
    """
    try:
        # Get or create user
        user = get_user_by_phone(user_phone)
        if not user:
            user_id = add_user({"phone": user_phone})
            if not user_id:
                return None
        else:
            user_id = str(user['_id'])
        
        # Check for active session
        active_session = get_active_session(user_id)
        if active_session:
            return str(active_session['_id'])
        
        # Create new session
        session_id = create_session(
            user_id=user_id,
            phone=user_phone,
            call_sid=call_sid,
            session_type="inbound" if not call_sid else "outbound"
        )
        
        return session_id
    except Exception as e:
        print(f"Error getting/creating session: {e}")
        return None


def save_conversation_turn(
    user_phone: str,
    user_message: str,
    assistant_response: str,
    session_id: Optional[str] = None,
    risk_flag: bool = False,
    retrieved_docs: Optional[List[Dict[str, Any]]] = None
) -> bool:
    """
    Save a complete conversation turn (user message + assistant response).
    
    Args:
        user_phone: User's phone number
        user_message: User's message
        assistant_response: Assistant's response
        session_id: Session ID (created if not provided)
        risk_flag: Whether crisis keywords were detected
        retrieved_docs: Documents retrieved from RAG
    
    Returns:
        True if successful, False otherwise
    """
    try:
        user_id = get_userid_by_phone(user_phone)
        if not user_id:
            return False
        
        # Get or create session
        if not session_id:
            session_id = get_or_create_session(user_phone)
            if not session_id:
                return False
        
        # Save user message
        metadata_user = {}
        if retrieved_docs:
            metadata_user['retrieved_docs'] = [
                {"id": doc.get("id"), "score": doc.get("score")}
                for doc in retrieved_docs[:3]
            ]
        
        add_transcript(
            session_id=session_id,
            user_id=user_id,
            role="user",
            message=user_message,
            risk_flag=risk_flag,
            metadata=metadata_user
        )
        
        # Save assistant response
        add_transcript(
            session_id=session_id,
            user_id=user_id,
            role="assistant",
            message=assistant_response,
            risk_flag=False,
            metadata={}
        )
        
        return True
    except Exception as e:
        print(f"Error saving conversation turn: {e}")
        return False


def get_rag_context(query: str, top_k: int = 5) -> List[Dict[str, Any]]:
    """
    Retrieve relevant context from Pinecone for RAG.
    
    Args:
        query: User query
        top_k: Number of documents to retrieve
    
    Returns:
        List of relevant documents
    """
    try:
        return query_similar(query, top_k=top_k)
    except Exception as e:
        print(f"Error retrieving RAG context: {e}")
        return []


def format_conversation_history(user_phone: str, max_messages: int = 10) -> List[Dict[str, str]]:
    """
    Format conversation history for LLM context.
    Uses transcripts collection (where actual conversation is stored).
    
    Args:
        user_phone: User's phone number
        max_messages: Maximum number of recent messages to include
    
    Returns:
        List of formatted messages for LLM
    """
    try:
        from .mongodb import get_session_transcripts, get_active_session, get_userid_by_phone
        
        user_id = get_userid_by_phone(user_phone)
        if not user_id:
            print(f"⚠️ No user found for phone: {user_phone}")
            return []
        
        # Get active session
        active_session = get_active_session(user_id)
        if not active_session:
            print(f"⚠️ No active session for user: {user_id}")
            return []
        
        session_id = str(active_session['_id'])
        
        # Get transcripts from session (this is where save_conversation_turn stores data)
        transcripts = get_session_transcripts(session_id)
        
        if not transcripts:
            print(f"⚠️ No transcripts found for session: {session_id}")
            return []
        
        # Format transcripts as messages for LLM
        messages = []
        for t in transcripts[-max_messages:]:
            messages.append({
                "role": t.get("role", "user"),
                "content": t.get("message", "")
            })
        
        print(f"📜 Loaded {len(messages)} messages from history")
        return messages
        
    except Exception as e:
        print(f"Error formatting conversation history: {e}")
        import traceback
        traceback.print_exc()
        return []


