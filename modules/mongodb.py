"""
MongoDB Module
Handles all database operations for users, sessions, transcripts, and analytics.
Provides session management, conversation history, and risk detection tracking.
"""
from pymongo import MongoClient, ASCENDING, DESCENDING
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from bson.objectid import ObjectId
import config

# Initialize MongoDB client and database
try:
    client = MongoClient(
        config.MONGODB_URI,
        serverSelectionTimeoutMS=5000,
        connectTimeoutMS=5000
    )
    # Test connection
    client.admin.command('ping')
    db = client[config.MONGODB_DB_NAME]
    MONGODB_AVAILABLE = True
except Exception as e:
    print(f"⚠️ MongoDB connection failed: {e}")
    print("⚠️ App will continue without MongoDB (using Google Sheets only)")
    client = None
    db = None
    MONGODB_AVAILABLE = False

# Collection Definitions
users_collection = db.users if MONGODB_AVAILABLE else None
sessions_collection = db.sessions if MONGODB_AVAILABLE else None
transcripts_collection = db.transcripts if MONGODB_AVAILABLE else None
therapy_progress_collection = db.therapy_progress if MONGODB_AVAILABLE else None
appointments_collection = db.appointments if MONGODB_AVAILABLE else None
chat_history_collection = db.chat_history if MONGODB_AVAILABLE else None


def init_mongodb():
    """
    Initialize MongoDB collections and create indexes for optimal performance.
    Should be called on application startup.
    """
    if not MONGODB_AVAILABLE:
        print("⚠️ MongoDB not available - skipping index creation")
        return
        
    try:
        # User indexes
        users_collection.create_index([("phone", ASCENDING)], unique=True)
        users_collection.create_index([("email", ASCENDING)], sparse=True)
        users_collection.create_index([("created_at", DESCENDING)])
        
        # Session indexes
        sessions_collection.create_index([("user_id", ASCENDING)])
        sessions_collection.create_index([("phone", ASCENDING)])
        sessions_collection.create_index([("session_start", DESCENDING)])
        sessions_collection.create_index([("status", ASCENDING)])
        sessions_collection.create_index([("call_sid", ASCENDING)], sparse=True)
        
        # Transcript indexes
        transcripts_collection.create_index([("session_id", ASCENDING)])
        transcripts_collection.create_index([("user_id", ASCENDING)])
        transcripts_collection.create_index([("timestamp", DESCENDING)])
        transcripts_collection.create_index([("risk_flag", ASCENDING)])
        
        # Chat history indexes
        chat_history_collection.create_index([("user_id", ASCENDING)], unique=True)
        
        print("MongoDB indexes created successfully")
        return True
        
    except Exception as e:
        print(f"Error initializing MongoDB: {e}")
        return False


# ==================== User Operations ====================

def add_user(user_data: Dict[str, Any]) -> Optional[str]:
    """
    Create a new user.
    
    Args:
        user_data: User information (phone, name, email, etc.)
    
    Returns:
        User ID (string) or None on error
    """
    if not MONGODB_AVAILABLE:
        return None
        
    try:
        user_data['created_at'] = datetime.utcnow()
        user_data['has_interacted_before'] = False
        result = users_collection.insert_one(user_data)
        return str(result.inserted_id)
    except Exception as e:
        print(f"Error adding user: {e}")
        return None


def get_user(user_id: str) -> Optional[Dict[str, Any]]:
    """Get user by ID."""
    try:
        return users_collection.find_one({"_id": ObjectId(user_id)})
    except Exception as e:
        print(f"Error getting user: {e}")
        return None


def get_user_by_phone(phone: str) -> Optional[Dict[str, Any]]:
    """Get user by phone number."""
    try:
        return users_collection.find_one({"phone": phone})
    except Exception as e:
        print(f"Error getting user by phone: {e}")
        return None


def update_user(user_id: str, update_data: Dict[str, Any]) -> bool:
    """Update user information."""
    try:
        update_data['updated_at'] = datetime.utcnow()
        users_collection.update_one(
            {"_id": ObjectId(user_id)},
            {"$set": update_data}
        )
        return True
    except Exception as e:
        print(f"Error updating user: {e}")
        return False


def get_userid_by_phone(phone: str) -> Optional[str]:
    """Get user ID by phone number."""
    try:
        user = users_collection.find_one({"phone": phone})
        return str(user['_id']) if user else None
    except Exception as e:
        print(f"Error getting user ID: {e}")
        return None


def verify_user(phone: str) -> bool:
    """Check if user exists."""
    return users_collection.find_one({"phone": phone}) is not None


def has_interacted_before(phone: str) -> bool:
    """Check if user has interacted before."""
    try:
        user = users_collection.find_one({"phone": phone})
        if user:
            return user.get('has_interacted_before', False)
        return False
    except Exception as e:
        print(f"Error checking interaction: {e}")
        return False


def set_interacted_before(phone: str) -> bool:
    """Mark user as having interacted."""
    try:
        users_collection.update_one(
            {"phone": phone},
            {"$set": {"has_interacted_before": True, "last_interaction": datetime.utcnow()}}
        )
        return True
    except Exception as e:
        print(f"Error setting interaction: {e}")
        return False


# ==================== Session Operations ====================

def create_session(
    user_id: str,
    phone: str,
    call_sid: Optional[str] = None,
    session_type: str = "inbound"
) -> Optional[str]:
    """
    Create a new call session.
    
    Args:
        user_id: User ID
        phone: User phone number
        call_sid: Twilio call SID
        session_type: 'inbound' or 'outbound'
    
    Returns:
        Session ID (string) or None on error
    """
    try:
        session_data = {
            "user_id": user_id,
            "phone": phone,
            "call_sid": call_sid,
            "session_type": session_type,
            "session_start": datetime.utcnow(),
            "session_end": None,
            "status": "active",
            "message_count": 0,
            "duration_seconds": 0,
            "risk_detected": False,
            "metadata": {}
        }
        result = sessions_collection.insert_one(session_data)
        return str(result.inserted_id)
    except Exception as e:
        print(f"Error creating session: {e}")
        return None


def get_session(session_id: str) -> Optional[Dict[str, Any]]:
    """Get session by ID."""
    try:
        return sessions_collection.find_one({"_id": ObjectId(session_id)})
    except Exception as e:
        print(f"Error getting session: {e}")
        return None


def get_active_session(user_id: str) -> Optional[Dict[str, Any]]:
    """Get user's active session if one exists."""
    try:
        return sessions_collection.find_one(
            {"user_id": user_id, "status": "active"},
            sort=[("session_start", DESCENDING)]
        )
    except Exception as e:
        print(f"Error getting active session: {e}")
        return None


def end_session(session_id: str) -> bool:
    """End a session and calculate duration."""
    try:
        session = get_session(session_id)
        if not session:
            return False
        
        end_time = datetime.utcnow()
        duration = (end_time - session['session_start']).total_seconds()
        
        sessions_collection.update_one(
            {"_id": ObjectId(session_id)},
            {
                "$set": {
                    "session_end": end_time,
                    "status": "completed",
                    "duration_seconds": duration
                }
            }
        )
        return True
    except Exception as e:
        print(f"Error ending session: {e}")
        return False


def update_session(session_id: str, update_data: Dict[str, Any]) -> bool:
    """Update session information."""
    try:
        sessions_collection.update_one(
            {"_id": ObjectId(session_id)},
            {"$set": update_data}
        )
        return True
    except Exception as e:
        print(f"Error updating session: {e}")
        return False


def get_user_sessions(
    user_id: str,
    limit: int = 10,
    skip: int = 0
) -> List[Dict[str, Any]]:
    """Get user's session history."""
    try:
        return list(
            sessions_collection.find({"user_id": user_id})
            .sort("session_start", DESCENDING)
            .skip(skip)
            .limit(limit)
        )
    except Exception as e:
        print(f"Error getting user sessions: {e}")
        return []


# ==================== Transcript Operations ====================

def add_transcript(
    session_id: str,
    user_id: str,
    role: str,
    message: str,
    risk_flag: bool = False,
    metadata: Optional[Dict[str, Any]] = None
) -> Optional[str]:
    """
    Add a transcript entry for a conversation turn.
    
    Args:
        session_id: Session ID
        user_id: User ID
        role: 'user' or 'assistant'
        message: Message content
        risk_flag: Whether this message was flagged for crisis/risk
        metadata: Additional metadata (sentiment, retrieval docs, etc.)
    
    Returns:
        Transcript ID (string) or None on error
    """
    try:
        transcript_data = {
            "session_id": session_id,
            "user_id": user_id,
            "role": role,
            "message": message,
            "timestamp": datetime.utcnow(),
            "risk_flag": risk_flag,
            "metadata": metadata or {}
        }
        result = transcripts_collection.insert_one(transcript_data)
        
        # Update session message count
        sessions_collection.update_one(
            {"_id": ObjectId(session_id)},
            {"$inc": {"message_count": 1}}
        )
        
        # Flag session if risk detected
        if risk_flag:
            sessions_collection.update_one(
                {"_id": ObjectId(session_id)},
                {"$set": {"risk_detected": True}}
            )
        
        return str(result.inserted_id)
    except Exception as e:
        print(f"Error adding transcript: {e}")
        return None


def get_session_transcripts(session_id: str) -> List[Dict[str, Any]]:
    """Get all transcripts for a session."""
    try:
        return list(
            transcripts_collection.find({"session_id": session_id})
            .sort("timestamp", ASCENDING)
        )
    except Exception as e:
        print(f"Error getting session transcripts: {e}")
        return []


def get_recent_transcripts(
    user_id: str,
    limit: int = 20
) -> List[Dict[str, Any]]:
    """Get recent transcripts for a user across all sessions."""
    try:
        return list(
            transcripts_collection.find({"user_id": user_id})
            .sort("timestamp", DESCENDING)
            .limit(limit)
        )
    except Exception as e:
        print(f"Error getting recent transcripts: {e}")
        return []


def get_flagged_transcripts(days: int = 7) -> List[Dict[str, Any]]:
    """Get all risk-flagged transcripts from recent days."""
    try:
        cutoff = datetime.utcnow() - timedelta(days=days)
        return list(
            transcripts_collection.find({
                "risk_flag": True,
                "timestamp": {"$gte": cutoff}
            })
            .sort("timestamp", DESCENDING)
        )
    except Exception as e:
        print(f"Error getting flagged transcripts: {e}")
        return []


# ==================== Session Log Operations (Legacy) ====================

def add_session_log(session_data: Dict[str, Any]) -> Optional[str]:
    """Legacy function - use create_session() instead."""
    return create_session(
        user_id=session_data.get('user_id'),
        phone=session_data.get('phone', ''),
        call_sid=session_data.get('call_sid')
    )


def get_session_logs(user_id: str) -> List[Dict[str, Any]]:
    """Legacy function - use get_user_sessions() instead."""
    return get_user_sessions(user_id)

# Therapy progress operations
def add_therapy_progress(progress_data):
    return therapy_progress_collection.insert_one(progress_data).inserted_id

def get_therapy_progress(user_id):
    return list(therapy_progress_collection.find({"user_id": user_id}))

def update_therapy_progress(progress_id, update_data):
    therapy_progress_collection.update_one({"_id": progress_id}, {"$set": update_data})

# Appointment operations
def book_appointment(userid,appointment_data):
    return appointments_collection.insert_one({"user_id":userid},{"appointment_data":appointment_data})

def get_appointments(user_id):
    return list(appointments_collection.find({"user_id": user_id}))

def update_appointment(appointment_id, update_data):
    appointments_collection.update_one({"_id": appointment_id}, {"$set": update_data})

def delete_appointment(appointment_id):
    appointments_collection.delete_one({"_id": appointment_id})

# Chat history operations
def set_chat_history(user_id, message_data):
    """
    Creates a new chat history record or updates an existing one for a user.
    """
    chat_history_collection.update_one(
        {"user_id": user_id},
        {"$push": {"messages": {"$each": message_data}}},  # Using $each to add all elements
        upsert=True
    )

def get_chat_history(user_id):
    """
    Retrieves the chat history for a specific user.
    """
    return chat_history_collection.find_one({"user_id": user_id})

def update_chat_history(user_id, update_data):
    """
    Updates the chat history record for a specific user.
    """
    chat_history_collection.update_one(
        {"user_id": user_id},
        {"$set": update_data}
    )