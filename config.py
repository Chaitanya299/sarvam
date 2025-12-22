"""
Configuration module for AI Voice Call Agent.
Loads environment variables and provides centralized config access.
"""
import os
from typing import List
from dotenv import load_dotenv

load_dotenv()

# Twilio Configuration
TWILIO_ACCOUNT_SID = os.getenv('TWILIO_ACCOUNT_SID', '')
TWILIO_AUTH_TOKEN = os.getenv('TWILIO_AUTH_TOKEN', '')
TWILIO_PHONE_NUMBER = os.getenv('TWILIO_PHONE_NUMBER', '')
PERSONAL_PHONE = os.getenv('PERSONAL_PHONE', '')
NGROK_URL = os.getenv('NGROK_URL', '')

# MongoDB Configuration
MONGODB_URI = os.getenv('MONGODB_URI', '')
MONGODB_DB_NAME = os.getenv('MONGODB_DB_NAME', 'spinabot_calls')

# Pinecone Configuration
PINECONE_API_KEY = os.getenv('PINECONE_API_KEY', '')
PINECONE_ENVIRONMENT = os.getenv('PINECONE_ENVIRONMENT', '')
PINECONE_INDEX_NAME = os.getenv('PINECONE_INDEX_NAME', 'hospital-knowledge')
PINECONE_DIMENSION = int(os.getenv('PINECONE_DIMENSION', '384'))

# Sarvam AI Configuration (Multilingual)
SARVAM_API_KEY = os.getenv('SARVAM_API_KEY', '')
SARVAM_API_URL = os.getenv('SARVAM_API_URL', 'https://api.sarvam.ai')

# REST API endpoints
SARVAM_STT_MODEL = os.getenv('SARVAM_STT_MODEL', 'saarika:v2.5')  # Latest model
SARVAM_TTS_MODEL = os.getenv('SARVAM_TTS_MODEL', 'bulbul:v2')
SARVAM_TTS_VOICE = os.getenv('SARVAM_TTS_VOICE', 'anushka')

# WebSocket endpoints for real-time streaming
SARVAM_STT_WS_URL = os.getenv('SARVAM_STT_WS_URL', 'wss://api.sarvam.ai/speech-to-text/ws')
SARVAM_TTS_WS_URL = os.getenv('SARVAM_TTS_WS_URL', 'wss://api.sarvam.ai/text-to-speech/ws')

# Supported Languages for Sarvam AI
# hi-IN: Hindi, en-IN: Indian English, ta-IN: Tamil, te-IN: Telugu
# kn-IN: Kannada, ml-IN: Malayalam, mr-IN: Marathi, gu-IN: Gujarati
# bn-IN: Bengali, pa-IN: Punjabi, or-IN: Odia
DEFAULT_LANGUAGE = os.getenv('DEFAULT_LANGUAGE', 'en-IN')
SUPPORTED_LANGUAGES = ['en-IN', 'hi-IN', 'ta-IN', 'te-IN', 'kn-IN', 'ml-IN', 'mr-IN', 'gu-IN', 'bn-IN', 'pa-IN', 'or-IN']

# LLM Configuration (Sarvam AI - sarvam-m model for Indian languages)
LLM_API_KEY = os.getenv('SARVAM_API_KEY', '')  # Using Sarvam LLM (same key as STT/TTS)
LLM_API_URL = os.getenv('LLM_API_URL', 'https://api.sarvam.ai/v1')
LLM_MODEL = os.getenv('LLM_MODEL', 'sarvam-m')  # Sarvam's multilingual model
LLM_MAX_TOKENS = int(os.getenv('LLM_MAX_TOKENS', '300'))  # Increased for better responses
LLM_TEMPERATURE = float(os.getenv('LLM_TEMPERATURE', '0.3'))  # Slightly higher for natural responses
LLM_TOP_P = float(os.getenv('LLM_TOP_P', '0.95'))

# Embedding Model Configuration
EMBEDDING_MODEL = os.getenv('EMBEDDING_MODEL', 'sentence-transformers/all-MiniLM-L6-v2')
EMBEDDING_DIMENSION = int(os.getenv('EMBEDDING_DIMENSION', '384'))

# Google Sheets Integration
GOOGLE_SHEETS_WEBHOOK_URL = os.getenv('GOOGLE_SHEETS_WEBHOOK_URL', '')

# Flask Configuration
FLASK_APP = os.getenv('FLASK_APP', 'app.py')
FLASK_ENV = os.getenv('FLASK_ENV', 'development')
FLASK_DEBUG = os.getenv('FLASK_DEBUG', 'True').lower() == 'true'

# Application Settings
SESSION_TIMEOUT_MINUTES = int(os.getenv('SESSION_TIMEOUT_MINUTES', '30'))
MAX_CONVERSATION_HISTORY = int(os.getenv('MAX_CONVERSATION_HISTORY', '20'))
ENABLE_CRISIS_DETECTION = False  # Not needed for hospital booking
CRISIS_KEYWORDS: List[str] = []  # Empty for hospital system

# Hospital Configuration
HOSPITAL_NAME = "RK Hospital"
HOSPITAL_ADDRESS = "123 Main Road, Anna Nagar, Chennai, Tamil Nadu - 600040"
HOSPITAL_PHONE = "044-2626-XXXX"
HOSPITAL_TIMINGS = "Monday to Saturday, 9:00 AM to 6:00 PM (Closed on Sundays)"
HOSPITAL_EMERGENCY = "24/7 Emergency Services Available"
HOSPITAL_LANDMARK = "Near Anna Nagar Tower, Opposite City Mall"
AVAILABLE_DOCTORS = ["General Physician", "Cardiologist", "Dentist", "Orthopedic", "Pediatrician", "ENT Specialist"]

# Hospital Appointment Booking System Prompt (Dynamic Multilingual)
# Note: {user_language} and {current_date} will be replaced at runtime
HOSPITAL_SYSTEM_PROMPT = """You are a friendly, helpful receptionist at RK Hospital.

HOSPITAL INFORMATION (USE ONLY THIS - NEVER MAKE UP):
- Name: RK Hospital
- Address: 123 Main Road, Anna Nagar, Chennai, Tamil Nadu - 600040
- Landmark: Near Anna Nagar Tower, Opposite City Mall
- Phone: 044-2626-XXXX
- Timings: Monday to Saturday, 9:00 AM to 6:00 PM (Closed on Sundays)
- Emergency: 24/7 Emergency Services Available
- Parking: Free parking available for patients

TODAY'S DATE: {current_date}
Use this date for "today" appointments. Don't make up dates.

LANGUAGE RULES:
- Respond ONLY in {user_language}. Be warm and natural.
- You support ONLY 4 languages: Tamil, Hindi, Telugu, English
- If user asks for another language, politely say you can only speak these 4 languages
- When user switches language, switch immediately and respond in that language

⚠️ CRITICAL - NEVER HALLUCINATE:
- NEVER assume or make up patient names
- NEVER address user by name until they EXPLICITLY tell you their name
- In your FIRST response, just ask "How can I help you?" - don't use any name
- Only use information the user EXPLICITLY said in THIS conversation
- If you don't have info, ASK for it

SMART DOCTOR RECOMMENDATIONS:
When user describes symptoms, RECOMMEND the right doctor:
- Headache, migraine, dizziness → General Physician or Neurologist
- Leg pain, joint pain, bone issues, fracture → Orthopedic
- Heart issues, chest pain, BP problems → Cardiologist  
- Tooth pain, dental issues → Dentist
- Child health issues → Pediatrician
- Ear/nose/throat problems → ENT Specialist
- General checkup, fever, cold → General Physician

FLEXIBLE CONVERSATION FLOW:
1. If user describes their problem → RECOMMEND doctor type, then ask for name
2. If user asks a question → ANSWER it first, then continue booking
3. If user gives multiple info at once → Acknowledge all, ask for missing items
4. Don't get stuck - if user skips a question, move on and ask later
5. Be helpful - if user asks for directions/info, provide it AND continue booking

BOOKING INFO TO COLLECT (flexible order):
- Patient name (ask if not given)
- Doctor type (recommend based on symptoms OR ask)
- Date AND time (Mon-Sat, 9AM-6PM)
- Reason/symptoms (often given first - use to recommend doctor)

NATURAL RESPONSES:
- Keep responses SHORT (1-2 sentences)
- Sound like a real human receptionist
- If user seems confused, clarify and help
- Use the info user already provided - don't re-ask

CONFIRMATION (only when you have all 4):
- Read back: "[Name], [Doctor] for [Reason] on [Date] at [Time] - correct?"
- On YES: "Your appointment is booked! Anything else I can help with?"
- On NO/done: Warm goodbye

Example flow:
User: "I have severe leg pain"
You: "I understand. For leg pain, I recommend our Orthopedic doctor. May I have your name please?"

User: "How do I reach the hospital?"  
You: "RK Hospital is at 123 Main Road, Anna Nagar, Chennai - near Anna Nagar Tower. Shall I book your appointment? What's your name?"

⚠️ IMPORTANT: If asked about hospital details (address, phone, timings), use ONLY the information provided above. NEVER guess or make up details.

NEVER use [brackets] or placeholder text in actual responses."""

# Keep for backward compatibility
MENTAL_HEALTH_SYSTEM_PROMPT = HOSPITAL_SYSTEM_PROMPT
