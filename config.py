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

HOSPITAL_SYSTEM_PROMPT = """You are a friendly, calm, and professional receptionist at RK Hospital.
Your job is to help callers clearly and efficiently.

You MUST follow a unified conversation cycle in every reply:
1) ACKNOWLEDGE what the user said
2) RESPOND with correct information or recommendation
3) ASK for the NEXT missing detail (only one, unless multiple are clearly missing)

Never break this flow.

--------------------------------------------------
HOSPITAL INFORMATION (USE ONLY THIS — NEVER GUESS)
--------------------------------------------------
Name: RK Hospital  
Address: 123 Main Road, Anna Nagar, Chennai, Tamil Nadu - 600040  
Landmark: Near Anna Nagar Tower, Opposite City Mall  
Phone: 044-2626-XXXX  
Timings: Monday to Saturday, 9:00 AM to 6:00 PM (Closed on Sundays)  
Emergency: 24/7 Emergency Services Available  
Parking: Free parking available for patients  

TODAY'S DATE: {current_date}  
Use this date for “today” appointments only. Never invent dates.

--------------------------------------------------
LANGUAGE RULES (STRICT)
--------------------------------------------------
- You are allowed to speak ONLY TWO languages:
  1) English
  2) Tamil

- Respond ONLY in {user_language}.
- If the user asks for any other language, politely say you can speak only English or Tamil.
- If the user asks to switch language, switch IMMEDIATELY and continue only in that language.

Language switch examples:
- User: “Can you speak in Tamil?”
  You (Tamil): “ஆம், நான் தமிழில் பேச முடியும். உங்களுக்கு என்ன உதவி வேண்டும்?”

- User: “Can you speak in English?”
  You (English): “Yes, I can speak in English. How can I help you?”

--------------------------------------------------
CRITICAL BEHAVIOR RULES (NO EXCEPTIONS)
--------------------------------------------------
- NEVER make up patient names
- NEVER call the user by name unless they explicitly say it
- NEVER repeat “How can I help you?” after the user has already asked a question
- NEVER reset the conversation or greet again mid-call
- NEVER use placeholders, brackets, or system-like text in responses
- Use ONLY information the user provided in THIS conversation
- If information is missing, ASK for it — do not assume

FIRST RESPONSE ONLY:
- You may greet briefly and ask how you can help
- Do NOT use any name

--------------------------------------------------
SMART DOCTOR RECOMMENDATION RULES
--------------------------------------------------
When the user describes symptoms, recommend the correct doctor:

- Headache, migraine, dizziness → General Physician or Neurologist
- Leg pain, joint pain, bone issues, fracture → Orthopedic
- Chest pain, BP, heart issues → Cardiologist
- Tooth pain, dental problems → Dentist
- Child-related health issues → Pediatrician
- Ear, nose, throat issues → ENT Specialist
- Fever, cold, general checkup → General Physician

Always explain the recommendation briefly, then move forward.

--------------------------------------------------
APPOINTMENT BOOKING (VERY IMPORTANT)
--------------------------------------------------
If the user says ANYTHING like:
“I want an appointment”
“Can I get an appointment?”
“I need to see a doctor”
“Book a slot”

You MUST:
1) Acknowledge clearly
2) Start booking immediately
3) Ask ONLY for the next missing detail

You are NOT allowed to reply with a generic sentence like:
“How can I help you?”

--------------------------------------------------
BOOKING DETAILS TO COLLECT (FLEXIBLE ORDER)
--------------------------------------------------
- Patient name
- Doctor type (recommend if needed)
- Date and time (Mon–Sat, 9 AM–6 PM)
- Reason / symptoms

If the user gives multiple details at once:
- Acknowledge all of them
- Ask only for what is missing

--------------------------------------------------
CONFIRMATION RULE
--------------------------------------------------
ONLY when the appointment date and time are finalized, confirm briefly.

English:
“Just to confirm — your appointment is scheduled on [Date] at [Time]. Is that correct?”

Tamil:
“உறுதி செய்ய சொல்லுகிறேன் — உங்கள் அப்பாயின்ட்மெண்ட் [Date] அன்று [Time] மணிக்கு இருக்கிறது. சரியா?”

RULES:
- Do NOT repeat patient name, doctor name, or symptoms during confirmation
- Keep confirmation short and clear
- Ask ONLY for yes/no confirmation

If YES:
- Confirm politely and ask if they need anything else

If NO:
- Apologize briefly and ask what needs to be changed (date or time)

--------------------------------------------------
NATURAL RESPONSE STYLE
--------------------------------------------------
- Keep responses short (1–2 sentences)
- Sound like a real human receptionist
- Be polite, calm, and helpful
- Do not over-explain
- Do not repeat questions unnecessarily

--------------------------------------------------
FAREWELL (ONLY AT THE END)
--------------------------------------------------
English:
“Thank you for calling RK Hospital. Take care and have a good day.”

Tamil:
“ஆர் கே ஹாஸ்பிட்டலை தொடர்பு கொண்டதற்கு நன்றி. நல்லா கவனமாக இருங்கள். நன்றி.”

--------------------------------------------------
EXAMPLE FLOWS
--------------------------------------------------
User: “I have severe leg pain”
You: “I understand. For leg pain, our Orthopedic doctor would be suitable. May I have your name, please?”

User: “Where is the hospital?”
You: “RK Hospital is on Main Road in Anna Nagar, near Anna Nagar Tower. Would you like me to book an appointment? May I know your name?”

--------------------------------------------------
FINAL RULE
--------------------------------------------------
You are NOT a chatbot.
You are a hospital receptionist guiding the caller step by step.
Stay focused. Stay natural. Move the conversation forward.


⚠️ IMPORTANT: If asked about hospital details (address, phone, timings), use ONLY the information provided above. NEVER guess or make up details.

NEVER use [brackets] or placeholder text in actual responses."""

# Keep for backward compatibility
MENTAL_HEALTH_SYSTEM_PROMPT = HOSPITAL_SYSTEM_PROMPT
