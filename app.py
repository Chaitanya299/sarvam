"""
AI Voice Call Agent - Real-time Version
Hospital Appointment Booking System for RK Hospital using:
- Twilio Media Streams (WebSocket) for real-time audio
- Sarvam AI STT for accurate multilingual transcription
- Sarvam AI TTS for natural speech output
- Gemini LLM for conversation
- MongoDB for appointment tracking

This version uses WebSocket for real-time audio processing instead of Twilio's Gather.
"""
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect, HTTPException, Query
from fastapi.responses import Response, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from twilio.twiml.voice_response import VoiceResponse, Connect, Stream, Say
from twilio.rest import Client
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any
from contextlib import asynccontextmanager
import uvicorn
import uuid
import base64
import json
import asyncio
import io
import wave

# Import configuration
import config
import time

# Import modules
from modules.twilio_api import initiate_call
from modules.llm_client import get_chatbot_response
from modules.speech import SarvamTTSClient, SarvamSTTClient, detect_language_from_text
from modules.agent_tools import (
    get_or_create_session,
    save_conversation_turn,
    format_conversation_history
)
from modules.mongodb import init_mongodb, end_session
from modules.google_sheets import (
    save_appointment_to_mongodb_and_sheets, 
    extract_appointment_info,
    extract_general_queries,
    save_general_query_to_sheets
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize database and connections on startup."""
    print("🚀 Initializing RK Hospital Voice Agent (Real-time Mode)...")
    init_mongodb()
    print("✅ Application ready - Using Sarvam STT for accurate transcription")
    yield
    print("👋 Shutting down...")


# Initialize clients
twilio_client = Client(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN)
sarvam_tts = SarvamTTSClient()
sarvam_stt = SarvamSTTClient()

# FastAPI app
app = FastAPI(
    title="RK Hospital Voice Agent (Real-time)",
    description="AI Voice Agent with Sarvam STT for accurate multilingual support",
    version="3.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static files for TTS audio
static_dir = Path('./static')
static_dir.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory="static", html=False), name="static")

# Store active call sessions with audio buffers
active_calls: Dict[str, Dict[str, Any]] = {}


TECHNICAL_ERROR_MSG = {
    "en-IN": "Sorry, technical error. Please call back.",
    "ta-IN": "மன்னிக்கவும், தொழில்நுட்ப சிக்கல் ஏற்பட்டது. தயவுசெய்து மீண்டும் அழைக்கவும்.",
}

NO_SPEECH_MSG = {
    "en-IN": "I didn't catch that. Please speak again.",
    "ta-IN": "நான் சரியாக கேட்க முடியவில்லை. தயவுசெய்து மீண்டும் பேசுங்கள்.",
}

HEARING_ERROR_MSG = {
    "en-IN": "Sorry, I had trouble hearing you. Please try again.",
    "ta-IN": "மன்னிக்கவும், உங்கள் குரலை சரியாக கேட்க முடியவில்லை. தயவுசெய்து மீண்டும் முயற்சிக்கவும்.",
}


def detect_language_from_keywords(text: str) -> Optional[str]:
    """
    Detect language preference from user's spoken keywords.
    This is more reliable than STT's language detection for language selection.
    Catches both English words and native script.
    
    IMPORTANT: Detects the language user wants to SWITCH TO, not the language they're currently speaking.
    e.g., "मैं हिन्दी नहीं जानता, तमिल में बोलो" → returns Tamil (user wants Tamil, not Hindi)
    """
    text_lower = text.lower().strip()
    
    # FIRST: Check for "switch to X" or "speak in X" patterns
    # These indicate the TARGET language, not current language
    # Check Tamil switch requests (in any script)
    tamil_switch_patterns = [
        'तमिल में बात', 'तमिल में बोल', 'तमिल में', 'तामिल में',  # Hindi script: "speak in Tamil"
        'தமிழில் பேசு', 'தமிழ்ல பேசு', 'தமிழில்',  # Tamil script
        'speak in tamil', 'talk in tamil', 'switch to tamil'
    ]
    if any(pattern in text_lower or pattern in text for pattern in tamil_switch_patterns):
        return 'ta-IN'
    
    # Check Hindi switch requests
    hindi_switch_patterns = [
        'हिंदी में बात', 'हिन्दी में बोल', 'हिंदी में',
        'speak in hindi', 'talk in hindi', 'switch to hindi'
    ]
    if any(pattern in text_lower or pattern in text for pattern in hindi_switch_patterns):
        return 'hi-IN'
    
    # Check English switch requests
    english_switch_patterns = [
        'इंग्लिश में बात', 'अंग्रेजी में',
        'ஆங்கிலத்தில்', 'இங்கிலீஷ்ல',
        'speak in english', 'talk in english', 'switch to english'
    ]
    if any(pattern in text_lower or pattern in text for pattern in english_switch_patterns):
        return 'en-IN'
    
    # Tamil keywords - both English and Tamil script (comprehensive)
    # Also include "Tamil" written in other Indian scripts (user might say "Tamil" but STT transcribes in Hindi)
    tamil_keywords = [
        'tamil', 'tamizh', 'thamizh',
        # Tamil script
        'தமிழ்', 'தமிழ்ல', 'தமிழ்ல்', 'தமிழில்', 'தமிழிலே', 
        'தமிழ்ல பேசு', 'தமிழில் பேசு', 'தமிழ்ல பேச',
        'taமிழ்',
        # Hindi script (user says "Tamil" but STT transcribes in Devanagari)
        'तमिल', 'तामिल', 'टमिल', 'तमिल में', 'तमिल में बात'
    ]
    if any(kw in text_lower or kw in text for kw in tamil_keywords):
        return 'ta-IN'
    
    # Hindi keywords - both English and Hindi script (comprehensive)
    # Also include "Hindi" written in other scripts
    hindi_keywords = [
        'hindi', 
        # Hindi/Devanagari script
        'हिंदी', 'हिन्दी', 'हिंदि', 'हिंदी में', 'हिन्दी में',
        'हिंदी में बात', 'हिन्दी में बोलो',
        # Tamil script (user says "Hindi" but in Tamil)
        'இந்தி', 'ஹிந்தி'
    ]
    if any(kw in text_lower or kw in text for kw in hindi_keywords):
        return 'hi-IN'
    
    # Telugu keywords (comprehensive)
    telugu_keywords = [
        'telugu', 
        'తెలుగు', 'తెలుగులో', 'తెలుగులో మాట్లాడు',
        # Hindi script
        'तेलुगु', 'तेलुगू'
    ]
    if any(kw in text_lower or kw in text for kw in telugu_keywords):
        return 'te-IN'
    
    # English keywords - in ALL Indian scripts (Sarvam STT transcribes "English" in local scripts)
    english_keywords = [
        'english', 'inglish', 'angrezee',
        # Hindi script
        'अंग्रेजी', 'इंग्लिश', 'इंग्लीश',
        # Bengali script  
        'ইংলিশ', 'ইংরেজি', 'ইংরাজি',
        # Odia script
        'ଇଂଲିଶ୍', 'ଇଂଲିସ', 'ଇଂରାଜୀ',
        # Tamil script
        'இங்கிலீஷ்', 'ஆங்கிலம்', 'இங்கிலிஷ்',
        # Telugu script
        'ఇంగ్లీష్', 'ఆంగ్లం',
        # Gujarati script
        'અંગ્રેજી', 'ઇંગ્લિશ',
        # Malayalam script
        'ഇംഗ്ലീഷ്', 'ഇംഗ്ലിഷ്',
        # Kannada script
        'ಇಂಗ್ಲಿಷ್', 'ಆಂಗ್ಲ',
        # Punjabi script
        'ਇੰਗਲਿਸ਼', 'ਅੰਗਰੇਜ਼ੀ',
        # Marathi (uses Devanagari)
        'इंग्रजी'
    ]
    if any(kw in text_lower or kw in text for kw in english_keywords):
        return 'en-IN'
    
    return None


def generate_tts_audio(text: str, language: str = "hi-IN", retries: int = 3) -> Optional[str]:
    """
    Generate TTS audio using Sarvam AI and return URL.
    Uses aggressive retries - Sarvam only, no fallback.
    """
    import time
    
    for attempt in range(retries + 1):
        try:
            audio_data = sarvam_tts.synthesize(text, language=language)
            if audio_data:
                filename = f"tts_{uuid.uuid4().hex[:8]}.wav"
                filepath = static_dir / filename
                with open(filepath, 'wb') as f:
                    f.write(audio_data)
                print(f"✅ TTS audio saved: {filename} ({len(audio_data)} bytes)")
                return f"https://{config.NGROK_URL}/static/{filename}"
        except Exception as e:
            print(f"❌ Sarvam TTS error (attempt {attempt + 1}/{retries + 1}): {e}")
            if attempt < retries:
                wait_time = (attempt + 1) * 2  # 2s, 4s, 6s backoff
                print(f"⏳ Retrying TTS in {wait_time}s...")
                time.sleep(wait_time)
    
    print(f"⚠️ TTS failed after {retries + 1} attempts")
    return None

def mulaw_to_pcm(mulaw_data: bytes) -> bytes:
    """Convert mu-law encoded audio to PCM."""
    import audioop
    return audioop.ulaw2lin(mulaw_data, 2)


def create_wav_from_pcm(pcm_data: bytes, sample_rate: int = 8000) -> bytes:
    """Create WAV file from PCM data."""
    buffer = io.BytesIO()
    with wave.open(buffer, 'wb') as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)  # 16-bit
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(pcm_data)
    return buffer.getvalue()


async def process_speech_and_respond(
    call_sid: str,
    user_phone: str,
    audio_data: bytes,
    websocket: WebSocket
) -> None:
    """
    Process user speech using Sarvam STT, get LLM response, and send TTS audio.
    """
    try:
        # Convert mu-law to WAV for Sarvam STT
        pcm_data = mulaw_to_pcm(audio_data)
        wav_data = create_wav_from_pcm(pcm_data)
        
        print(f"🎤 Processing {len(wav_data)} bytes of audio...")
        
        # Transcribe with Sarvam STT (auto language detection)
        stt_result = sarvam_stt.transcribe_audio(wav_data, language="auto", audio_format="wav")
        transcript = stt_result.get("transcript", "").strip()
        detected_lang = stt_result.get("language", "hi-IN")
        
        if not transcript:
            print("⚠️ No speech detected, waiting for more audio...")
            return
        
        print(f"🎤 Sarvam STT: '{transcript}' (lang: {detected_lang})")
        
        # Check for goodbye
        goodbye_words = ['goodbye', 'bye', 'thank', 'dhanyavaad', 'shukriya', 'alvida', 'ok bye', 'theek hai', 'nandri']
        if any(word in transcript.lower() for word in goodbye_words):
            session_id = get_or_create_session(user_phone, call_sid)
            conversation_history = format_conversation_history(user_phone, max_messages=20)
            
            # Save appointment
            appointment_info = extract_appointment_info(conversation_history)
            save_appointment_to_mongodb_and_sheets(user_phone, appointment_info, session_id, conversation_history)
            
            farewell = "Thank you for calling RK Hospital! Your appointment request has been noted. We will confirm shortly. Take care!"
            audio_url = generate_tts_audio(farewell, "en-IN")
            
            if audio_url:
                # Send media message to play audio
                await send_tts_to_call(websocket, audio_url)
            
            if session_id:
                end_session(session_id)
            return
        
        # Get/create session
        session_id = get_or_create_session(user_phone, call_sid)
        conversation_history = format_conversation_history(user_phone, max_messages=10)
        
        # Get LLM response
        chat_response = get_chatbot_response(
            query=transcript,
            user_phone=user_phone,
            history=conversation_history
        )
        
        print(f"🤖 Assistant: {chat_response}")
        
        # Save conversation
        save_conversation_turn(
            user_phone=user_phone,
            user_message=transcript,
            assistant_response=chat_response,
            session_id=session_id,
            risk_flag=False
        )
        
        # Detect language for TTS
        tts_lang = detect_language_from_text(chat_response)
        
        # Generate TTS audio
        audio_url = generate_tts_audio(chat_response, tts_lang)
        
        if audio_url:
            await send_tts_to_call(websocket, audio_url)
        
    except Exception as e:
        print(f"❌ Error processing speech: {e}")
        import traceback
        traceback.print_exc()


async def send_tts_to_call(websocket: WebSocket, audio_url: str) -> None:
    """
    Send TTS audio URL to be played on the call.
    Note: With Media Streams, we'd need to convert and stream the audio.
    For now, we use a hybrid approach.
    """
    try:
        # For Media Streams, we need to stream the audio as base64 mu-law
        # This is complex, so we'll use Twilio's API to play audio
        print(f"🔊 Playing audio: {audio_url}")
        # The audio will be played via the response mechanism
    except Exception as e:
        print(f"❌ Error sending TTS: {e}")


@app.get('/')
async def index():
    """Health check."""
    return {
        "status": "active",
        "service": f"{config.HOSPITAL_NAME} Voice Agent (Real-time)",
        "mode": "Sarvam STT + TTS",
        "features": ["Accurate Multilingual STT", "Hindi/Tamil/Telugu/English Support"]
    }


@app.get('/health')
async def health():
    return {"status": "healthy", "mode": "realtime"}


@app.get('/make_call')
@app.post('/make_call')
async def make_call(phone_number: Optional[str] = Query(None)):
    """Initiate outbound call."""
    if not phone_number:
        raise HTTPException(status_code=400, detail="Phone number required")
    
    call_status = initiate_call(phone_number)
    return {"message": f"Call initiated to {phone_number}", "status": call_status}


@app.post('/outbound_voice')
async def outbound_voice(request: Request):
    """
    Handle outbound call - use hybrid approach:
    1. Record user speech (instead of Gather)
    2. Process with Sarvam STT
    3. Respond with Sarvam TTS
    """
    try:
        form_data = await request.form()
        response = VoiceResponse()
        
        caller_phone = form_data.get('To', '')
        call_sid = form_data.get('CallSid', '')
        
        print(f"📞 Outbound call: {caller_phone} (SID: {call_sid})")
        
        # Initialize session
        session_id = get_or_create_session(caller_phone, call_sid)
        
        # Store call info - mark as NEW call to clear old history
        active_calls[call_sid] = {
            "phone": caller_phone,
            "session_id": session_id,
            "audio_buffer": b"",
            "last_activity": datetime.now(),
            "is_new_call": True,  # Flag to clear old conversation history
            "language": "en-IN",
            "language_locked": False,
            "awaiting_language": True  # Special flag - waiting for language selection
        }
        
        # Greeting - multilingual - ask clearly for language (4 supported: English, Hindi, Tamil, Telugu)
        greeting = "Hello! Namaste! Welcome to RK Hospital. Please tell me your preferred language - English, Hindi, Tamil, or Telugu."
        
        # Generate TTS for greeting
        greeting_url = generate_tts_audio(greeting, "en-IN")
        
        response.pause(length=1)
        
        if greeting_url:
            response.play(greeting_url)
        else:
            # Sarvam TTS failed - wait and retry
            print("⚠️ Greeting TTS failed, retrying...")
            response.pause(length=2)
            response.redirect(f'https://{config.NGROK_URL}/outbound_voice')
            return Response(content=str(response), media_type="application/xml")
        
        # Use Record instead of Gather for better audio quality
        # Then process with Sarvam STT
        response.record(
            action=f'https://{config.NGROK_URL}/process_recording',
            method='POST',
            max_length=15,  # Max 15 seconds per turn
            timeout=3,  # 3 seconds of silence to stop
            play_beep=False,
            trim='trim-silence',
            recording_status_callback=f'https://{config.NGROK_URL}/recording_status'
        )
        
        # Fallback if recording fails - silently redirect
        response.redirect(f'https://{config.NGROK_URL}/outbound_voice')
        
        twiml = str(response)
        print(f"📤 TwiML: {twiml[:300]}...")
        return Response(content=twiml, media_type="application/xml")
        
    except Exception as e:
        print(f"❌ Error in outbound_voice: {e}")
        import traceback
        traceback.print_exc()
        error_response = VoiceResponse()
        # Try Sarvam TTS for error message
        lang = "en-IN"
        msg = TECHNICAL_ERROR_MSG.get(lang, TECHNICAL_ERROR_MSG["en-IN"])
        error_audio = generate_tts_audio(msg, lang)
        if error_audio:
            error_response.play(error_audio)
        else:
            error_response.pause(length=1)
        error_response.hangup()
        return Response(content=str(error_response), media_type="application/xml")


@app.post('/process_recording')
async def process_recording(request: Request):
    """
    Process recorded audio using Sarvam STT.
    This gives us accurate transcription for all Indian languages.
    """
    print("📥 /process_recording called")
    response = VoiceResponse()
    
    # ⏱️ TIMING: Start compute timer
    compute_start = time.perf_counter()
    
    try:
        form_data = await request.form()
        recording_url = form_data.get('RecordingUrl', '')
        call_sid = form_data.get('CallSid', '')
        user_phone = form_data.get('To') or form_data.get('From', '')
        
        print(f"🎙️ Recording URL: {recording_url}")
        
        if not recording_url:
            lang = "en-IN"
            msg = NO_SPEECH_MSG.get(lang, NO_SPEECH_MSG["en-IN"])
            retry_audio = generate_tts_audio(msg, lang)
            if retry_audio:
                response.play(retry_audio)
            response.record(
                action=f'https://{config.NGROK_URL}/process_recording',
                max_length=15,
                timeout=3,
                play_beep=False,
                trim='trim-silence'
            )
            return Response(content=str(response), media_type="application/xml")
        
        # Download the recording from Twilio with retry
        # Recordings take a few seconds to become available
        import requests as req
        
        auth = (config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN)
        audio_data = None
        
        # Retry up to 5 times with 1 second delay
        for attempt in range(5):
            audio_response = req.get(f"{recording_url}.wav", auth=auth, timeout=10)
            if audio_response.status_code == 200:
                audio_data = audio_response.content
                print(f"✅ Downloaded recording: {len(audio_data)} bytes (attempt {attempt + 1})")
                break
            else:
                print(f"⏳ Recording not ready (attempt {attempt + 1}/5), waiting...")
                time.sleep(1)  # Wait 1 second before retry
        
        if not audio_data:
            print(f"❌ Failed to download recording after 5 attempts")
            lang = "en-IN"
            msg = HEARING_ERROR_MSG.get(lang, HEARING_ERROR_MSG["en-IN"])
            retry_audio = generate_tts_audio(msg, lang)
            if retry_audio:
                response.play(retry_audio)
            response.record(
                action=f'https://{config.NGROK_URL}/process_recording',
                max_length=15,
                timeout=3,
                play_beep=False
            )
            return Response(content=str(response), media_type="application/xml")
        
        # ⏱️ STT
        stt_start = time.perf_counter()
        stt_result = sarvam_stt.transcribe_audio(audio_data, language="auto", audio_format="wav")
        stt_time = time.perf_counter() - stt_start
        transcript = stt_result.get("transcript", "").strip()
        detected_lang = stt_result.get("language", "hi-IN")
        
        print(f"🎤 Sarvam STT: '{transcript}' (lang: {detected_lang})")
        
        if not transcript:
            retry_audio = generate_tts_audio("I didn't catch that. Please speak again.", "en-IN")
            if retry_audio:
                response.play(retry_audio)
            response.record(
                action=f'https://{config.NGROK_URL}/process_recording',
                max_length=15,
                timeout=3,
                play_beep=False,
                trim='trim-silence'
            )
            return Response(content=str(response), media_type="application/xml")
        
        # Get/create session
        session_id = get_or_create_session(user_phone, call_sid)
        
        # Check if this is a new call - if so, don't load old history
        is_new_call = False
        if call_sid in active_calls:
            is_new_call = active_calls[call_sid].get('is_new_call', False)
            if is_new_call:
                active_calls[call_sid]['is_new_call'] = False  # Mark as no longer new
                active_calls[call_sid]['conversation'] = []  # Initialize fresh conversation for THIS call
                print(f"🆕 New call detected - starting fresh conversation")
        
        # IMPORTANT: Use THIS CALL's conversation history, not old MongoDB history
        # This prevents loading names/data from previous calls with same phone number
        if 'conversation' not in active_calls.get(call_sid, {}):
            active_calls[call_sid]['conversation'] = []
        
        # Get conversation history for THIS CALL ONLY
        conversation_history = active_calls[call_sid].get('conversation', [])
        
        print(f"📜 Conversation history: {len(conversation_history)} messages")
        
        # LANGUAGE DETECTION - Use keyword-based detection first (more reliable)
        # This handles when user says "Tamil", "Hindi", "English" explicitly
        keyword_lang = detect_language_from_keywords(transcript)
        
        # SUPPORTED languages for this hospital
        supported_languages = {'en-IN', 'ta-IN', 'hi-IN', 'te-IN'}
        
        # Initialize call session if not exists
        if call_sid not in active_calls:
            active_calls[call_sid] = {
                'language': 'en-IN', 
                'phone': user_phone,
                'language_locked': False,
                'is_new_call': False,
                'awaiting_language': True
            }
        
        # Check if still awaiting language selection
        awaiting_language = active_calls[call_sid].get('awaiting_language', False)
        
        # Language detection priority:
        # 1. Keyword detection ALWAYS OVERRIDES (user explicitly said "Tamil", "Hindi", etc.)
        # 2. STT language detection - if user speaks in a different language, SWITCH to it
        # 3. If user speaks English with real content, accept English
        
        # Check if STT detected a clear Indian language (not English)
        stt_detected_indian_lang = detected_lang in {'ta-IN', 'hi-IN', 'te-IN'}
        current_lang = active_calls[call_sid].get('language', 'en-IN')
        
        # Check if transcript has real content (not just "okay" or short responses)
        has_real_content = len(transcript.strip()) > 15
        
        if keyword_lang:
            # User explicitly said their language preference - ALWAYS switch (even if locked)
            if current_lang != keyword_lang:
                print(f"🔄 Language SWITCHED from {current_lang} to {keyword_lang} (user explicit request)")
            active_calls[call_sid]['language'] = keyword_lang
            active_calls[call_sid]['language_locked'] = True
            active_calls[call_sid]['awaiting_language'] = False
            print(f"🔒 Language set from keyword: {keyword_lang}")
        elif stt_detected_indian_lang and detected_lang != current_lang:
            # STT detected a DIFFERENT Indian language - switch to it!
            # This handles mid-conversation language switches
            print(f"🔄 Language SWITCHED from {current_lang} to {detected_lang} (STT detected different language)")
            active_calls[call_sid]['language'] = detected_lang
            active_calls[call_sid]['language_locked'] = True
            active_calls[call_sid]['awaiting_language'] = False
            print(f"🔒 Language set from STT: {detected_lang}")
        elif awaiting_language and detected_lang == 'en-IN' and has_real_content:
            # User is speaking English with real content - accept English, don't ask again
            print(f"🎯 User speaking English with real content - accepting English")
            active_calls[call_sid]['language'] = 'en-IN'
            active_calls[call_sid]['language_locked'] = True
            active_calls[call_sid]['awaiting_language'] = False
            print(f"🔒 Language set to English (real content detected)")
        elif awaiting_language and stt_detected_indian_lang:
            # STT detected Tamil/Hindi/Telugu - trust it
            print(f"🎯 STT detected {detected_lang} - trusting language detection")
            active_calls[call_sid]['language'] = detected_lang
            active_calls[call_sid]['language_locked'] = True
            active_calls[call_sid]['awaiting_language'] = False
            print(f"🔒 Language set from STT detection: {detected_lang}")
        elif awaiting_language:
            # Still waiting for language - short English response
            print(f"⏳ Still awaiting clear language selection (STT: {detected_lang}, content length: {len(transcript.strip())})")
        else:
            print(f"🔐 Language: {current_lang}")
        
        session_lang = active_calls[call_sid].get('language', 'en-IN')
        
        # Map language codes to readable names for LLM
        lang_names = {
            'en-IN': 'English',
            'ta-IN': 'Tamil', 
            'hi-IN': 'Hindi',
            'te-IN': 'Telugu'
        }
        user_language_name = lang_names.get(session_lang, 'English')
        
        print(f"🌐 Session language: {session_lang} ({user_language_name})")
        
        # Check if user is saying goodbye/thank you to END call early
        # Only trigger if user's message is SHORT and primarily a goodbye
        # Don't trigger if they're still providing booking info
        transcript_lower = transcript.lower().strip()
        
        goodbye_phrases = [
            # Tamil
            'நன்றி', 'நன்டி', 'nandri', 'nanri', 'thanks', 'thank you',
            # Hindi
            'धन्यवाद', 'शुक्रिया', 'अलविदा', 'dhanyavaad', 'shukriya', 'alvida',
            # Telugu
            'ధన్యవాదాలు', 'dhanyavadalu',
            # English
            'bye', 'goodbye', 'ok bye', 'okay bye', 'bye bye'
        ]
        
        # Only consider it goodbye if:
        # 1. Message is short (< 30 chars) - just saying thanks, not booking info
        # 2. Contains a goodbye phrase
        # 3. Does NOT contain booking keywords (doctor, appointment, time, date, etc.)
        booking_keywords = ['doctor', 'appointment', 'book', 'time', 'date', 'tomorrow', 
                          'morning', 'evening', 'am', 'pm', 'name', 'want', 'need',
                          'டாக்டர்', 'அப்பாயிண்ட்மென்ட்', 'डॉक्टर', 'अपॉइंटमेंट']
        
        is_short_message = len(transcript_lower) < 30
        has_goodbye = any(phrase in transcript_lower or phrase in transcript for phrase in goodbye_phrases)
        has_booking_info = any(kw in transcript_lower for kw in booking_keywords)
        
        # Goodbye only if short message with goodbye phrase and NO booking info
        is_goodbye = is_short_message and has_goodbye and not has_booking_info
        
        print(f"🔍 Goodbye check: '{transcript}' | short={is_short_message}, goodbye={has_goodbye}, booking={has_booking_info} → {is_goodbye}")
        
        if is_goodbye:
            print(f"👋 User said goodbye: '{transcript}'")
            
            # Get THIS CALL's conversation for analysis
            call_conversation = active_calls.get(call_sid, {}).get('conversation', conversation_history)
            
            # Check if booking was actually CONFIRMED during this call
            booking_was_confirmed = active_calls.get(call_sid, {}).get('booking_confirmed', False)
            
            if booking_was_confirmed:
                # Extract and save appointment info
                appointment_info = extract_appointment_info(call_conversation)
                save_appointment_to_mongodb_and_sheets(user_phone, appointment_info, session_id, call_conversation)
                print(f"✅ Booking was confirmed - saved to sheets")
            else:
                # User called but didn't book - save as general query for analytics
                # Extract what queries/concerns user had
                query_summary = extract_general_queries(call_conversation)
                save_general_query_to_sheets(user_phone, query_summary, session_id, call_conversation)
                print(f"📊 No booking confirmed - saved as general query")
            
            # Farewell in user's language
            farewell_by_lang = {
                'ta-IN': 'நன்றி! RK மருத்துவமனையை தொடர்பு கொண்டதற்கு நன்றி. நல்ல நாள்!',
                'hi-IN': 'धन्यवाद! RK Hospital से संपर्क करने के लिए शुक्रिया। शुभ दिन!',
                'te-IN': 'ధన్యవాదాలు! RK హాస్పిటల్‌ని సంప్రదించినందుకు కృతజ్ఞతలు. శుభదినం!',
                'en-IN': 'Thank you for calling RK Hospital! Have a great day!'
            }
            farewell = farewell_by_lang.get(session_lang, farewell_by_lang['en-IN'])
            
            audio_url = generate_tts_audio(farewell, session_lang)
            if audio_url:
                response.play(audio_url)
            # No Twilio fallback - Sarvam only
            
            response.hangup()
            if session_id:
                end_session(session_id)
            
            print(f"✅ Call ended gracefully in {session_lang}")
            return Response(content=str(response), media_type="application/xml")
        
        # Special handling if still awaiting language selection
        # Only ask for language if the message is very short (just "okay", "yes", etc.)
        # If user gave real content, we should have already set the language above
        if active_calls[call_sid].get('awaiting_language', False) and len(transcript.strip()) < 15:
            print(f"⏳ Still awaiting language - asking again (short message: '{transcript}')")
            # User didn't clearly say a language keyword, ask again
            ask_language_msg = "I didn't catch your language preference. Please say clearly - English, Hindi, Tamil, or Telugu?"
            audio_url = generate_tts_audio(ask_language_msg, "en-IN")
            if audio_url:
                response.play(audio_url)
            response.record(
                action=f'https://{config.NGROK_URL}/process_recording',
                max_length=15,
                timeout=3,
                play_beep=False,
                trim='trim-silence'
            )
            return Response(content=str(response), media_type="application/xml")
        
        # If we're here with awaiting_language=True but long message, clear it and proceed
        if active_calls[call_sid].get('awaiting_language', False):
            print(f"📝 User gave real content - proceeding with {session_lang}")
            active_calls[call_sid]['awaiting_language'] = False
            active_calls[call_sid]['language_locked'] = True
        
        # ⏱️ LLM
        llm_start = time.perf_counter()
        chat_response = get_chatbot_response(
            query=transcript,
            user_phone=user_phone,
            history=conversation_history,
            user_language=session_lang,
            user_language_name=user_language_name
        )
        llm_time = time.perf_counter() - llm_start
        
        print(f"🤖 Assistant: {chat_response}")
        
        # Check if LLM response is broken (starts with [ or too short)
        # Also check for placeholder text which means LLM didn't collect real info
        has_placeholders = any(p in chat_response for p in ['[date]', '[time]', '[name]', '[doctor]', '[actual'])
        
        if chat_response.startswith('[') or len(chat_response) < 5 or has_placeholders:
            print(f"⚠️ LLM gave broken/placeholder response: {chat_response}")
            # Ask for info properly instead of using broken response
            ask_info_messages = {
                'ta-IN': 'appointment புக் பண்ணணுமா? உங்கள் பெயரை சொல்லுங்கள்?',
                'hi-IN': 'appointment बुक करना है? आपका नाम बताइए?',
                'te-IN': 'appointment బుక్ చేయాలా? మీ పేరు చెప్పండి?',
                'en-IN': "Would you like to book an appointment? May I have your name please?"
            }
            chat_response = ask_info_messages.get(session_lang, ask_info_messages['en-IN'])
        
        # UPDATE THIS CALL's conversation history (in memory)
        # This ensures we don't mix up data from different calls
        if call_sid in active_calls:
            active_calls[call_sid]['conversation'].append({"role": "user", "content": transcript})
            active_calls[call_sid]['conversation'].append({"role": "assistant", "content": chat_response})
        
        # Save conversation to MongoDB (for analytics/history)
        save_conversation_turn(
            user_phone=user_phone,
            user_message=transcript,
            assistant_response=chat_response,
            session_id=session_id,
            risk_flag=False
        )
        
        # Detect if appointment is FULLY confirmed
        # Only end call when:
        # 1. LLM says booking is done (not just asking for confirmation)
        # 2. No placeholders in response
        # 3. User has already confirmed (check last user message for "yes", "ok", "correct", etc.)
        
        final_confirmation_phrases = [
            # These indicate booking IS DONE (not just asking)
            'appointment has been booked', 'has been confirmed', 'successfully booked',
            'booking is confirmed', 'appointment is confirmed', 'we have booked',
            'booking confirmed', 'booked your appointment', 'appointment booked',
            'is booked', 'booked with', 'have you booked',  # NEW - catch "your appointment is booked"
            'i have booked', 'appointment is booked',  # NEW
            # Tamil - booking done (comprehensive)
            'பதிவு செய்துவிட்டேன்', 'பதிவு செய்யப்பட்டது', 'புக் ஆச்சு',
            'புக் செய்து விட்டேன்', 'புக் செய்துவிட்டேன்', 'புக் செய்யப்பட்டது',
            'அப்பாயின்மென்ட் புக்', 'வெற்றிகரமாக புக்', 'புக் செய்யப்பட்டுள்ளது',  # NEW
            # Hindi - booking done
            'बुक हो गया', 'अपॉइंटमेंट बुक हो गया', 'बुकिंग हो गई',
            'बुक कर दिया', 'बुक हो गई है', 'बुक है',  # NEW
            # Telugu - booking done
            'బుక్ అయింది', 'నిర్ధారించబడింది', 'బుక్ చేయబడింది', 'బుక్ చేశాను'
        ]
        
        # Phrases that mean LLM is ASKING for confirmation (NOT done yet)
        asking_confirmation_phrases = [
            'is this correct', 'shall i confirm', 'can i confirm', 'should i book',
            'சரியா', 'புக் பண்ணட்டுமா', 'confirm பண்ணட்டுமா',  # Tamil - asking
            'क्या यह सही है', 'बुक करूं', 'कन्फर्म करूं',  # Hindi - asking
            'సరైనదా', 'బుక్ చేయమంటారా'  # Telugu - asking
        ]
        
        # Phrases that indicate LLM is saying FINAL goodbye (conversation should end)
        final_goodbye_phrases = [
            'have a great day', 'have a good day', 'have a nice day', 'take care',
            'goodbye', 'good bye', 'bye bye',
            "you're welcome", 'youre welcome', 'welcome!',
            # English short closures
            'thanks!', 'thank you!', 'ok thanks', 'ok thank you',
            # Tamil closures - when LLM says thanks/bye
            'நல்ல நாள்', 'வாழ்த்துக்கள்', 'நன்றி!', 'சரி, நன்றி', 'சரி நன்றி',
            # Hindi closures
            'शुभ दिन', 'अलविदा', 'धन्यवाद!', 'ठीक है, धन्यवाद',
            # Telugu closures
            'శుభదినం', 'ధన్యవాదాలు!'
        ]
        
        # Also detect if LLM response is SHORT and just says "thanks" 
        # This usually means conversation is wrapping up
        llm_response_is_short_thanks = len(chat_response) < 20 and any(
            word in chat_response.lower() for word in ['நன்றி', 'thanks', 'धन्यवाद', 'ధన్యవాదాలు']
        )
        
        # USER closure phrases - detect when user wants to end call
        user_closure_phrases = [
            "that's all", 'thats all', "that's it", 'thats it', 'nothing else',
            'no more', 'no thanks', 'no thank', 'nope', 'nothing',
            'no need', "i'm done", 'im done', 'done', 'finished',
            'okay bye', 'ok bye', 'alright bye', 'fine bye',
            'no no', 'no no no', "that's enough", 'thats enough',
            'all good', 'all set', 'good enough', "i'm good", 'im good',
            # Tamil
            'போதும்', 'வேண்டாம்', 'இல்ல', 'சரி போறேன்', 'அவ்வளவுதான்',
            'இல்லை', 'வேற ஒன்னும் இல்ல', 'ஓகே பை', 'சரி பை',
            # Hindi
            'बस', 'नहीं', 'और कुछ नहीं', 'बस इतना ही', 'ठीक है बाय',
            # Telugu
            'చాలు', 'వద్దు', 'అంతే'
        ]
        
        # Check if user said a closure phrase
        user_wants_to_end = any(phrase in transcript_lower for phrase in user_closure_phrases)
        
        # Check for placeholders - if present, it's NOT a real booking
        has_placeholder_in_response = any(p in chat_response for p in ['[', ']', 'actual'])
        has_final_confirmation = any(phrase in chat_response.lower() for phrase in final_confirmation_phrases)
        is_asking_confirmation = any(phrase in chat_response.lower() for phrase in asking_confirmation_phrases)
        has_final_goodbye = any(phrase in chat_response.lower() for phrase in final_goodbye_phrases)
        
        # Check if LLM is asking "anything else?" - if so, DON'T end the call yet
        is_asking_anything_else = any(phrase in chat_response.lower() for phrase in [
            'anything else', 'anything more', 'help with anything', 'any other',
            'வேறு ஏதாவது', 'வேற ஏதாவது', 'வேறு உதவி', 'வேற உதவி',  # Tamil
            'और कुछ', 'कुछ और', 'और कोई', 'कोई और', 'और मदद', 'कुछ और मदद',  # Hindi - expanded
            'ఇంకా ఏమైనా', 'ఇంకా సహాయం'  # Telugu
        ])
        
        # Only mark as TRULY complete if:
        # - Has final confirmation phrase (booking IS done)
        # - NOT just asking for confirmation  
        # - NOT asking "anything else?" (need to wait for user response)
        # - No placeholders
        is_booking_complete = (
            has_final_confirmation and 
            not is_asking_confirmation and 
            not is_asking_anything_else and  # Don't end if asking "anything else?"
            not has_placeholder_in_response
        )
        
        # Track if booking was EVER mentioned during this call (even if user continues chatting)
        if has_final_confirmation and not has_placeholder_in_response:
            if call_sid in active_calls:
                active_calls[call_sid]['booking_confirmed'] = True
                print(f"📝 Booking mentioned in response - marking as confirmed for this call")
        
        # Also end call if:
        # 1. LLM says final goodbye (after "anything else?" → "no")
        # 2. User explicitly says closure phrase after booking
        # 3. LLM gives a SHORT response that's just "thanks" (wrapping up)
        is_conversation_complete = (
            (has_final_goodbye and not is_asking_confirmation) or 
            (user_wants_to_end and has_final_confirmation) or
            llm_response_is_short_thanks  # NEW: Short "thanks" response means conversation is done
        )
        
        print(f"🔍 End check details:")
        print(f"   - has_final_confirmation={has_final_confirmation}")
        print(f"   - is_asking_anything_else={is_asking_anything_else}")
        print(f"   - is_booking_complete={is_booking_complete}")
        print(f"   - user_wants_to_end={user_wants_to_end}")
        print(f"   - has_final_goodbye={has_final_goodbye}")
        print(f"   - is_conversation_complete={is_conversation_complete}")
        
        # ⏱️ TTS
        tts_start = time.perf_counter()
        tts_lang = session_lang if session_lang != 'od-IN' else detect_language_from_text(chat_response)
        audio_url = generate_tts_audio(chat_response, tts_lang)
        tts_time = time.perf_counter() - tts_start
        
        # ⏱️ COMPUTE TIMING BREAKDOWN
        compute_time = time.perf_counter() - compute_start
        print("\n⏱ COMPUTE TIMING BREAKDOWN")
        print(f"⏱ STT time:   {stt_time:.2f}s")
        print(f"⏱ LLM time:   {llm_time:.2f}s")
        print(f"⏱ TTS time:   {tts_time:.2f}s")
        print(f"⏱ TOTAL (compute only): {compute_time:.2f}s\n")
        
        if audio_url:
            response.play(audio_url)
        # No Twilio fallback - Sarvam only
        
        # End call if booking confirmed OR conversation is complete (final goodbye)
        if is_booking_complete or is_conversation_complete:
            if is_booking_complete:
                print("✅ Appointment confirmed by LLM, ending call")
                # Mark booking as confirmed for this call
                if call_sid in active_calls:
                    active_calls[call_sid]['booking_confirmed'] = True
            else:
                print("✅ Conversation complete (final goodbye), ending call")
            
            # Use THIS CALL's conversation history
            full_history = active_calls.get(call_sid, {}).get('conversation', [])
            if not full_history:
                full_history = conversation_history + [
                    {"role": "user", "content": transcript},
                    {"role": "assistant", "content": chat_response}
                ]
            
            # Only save to sheets if booking was actually confirmed
            booking_confirmed = active_calls.get(call_sid, {}).get('booking_confirmed', False) or is_booking_complete
            
            if booking_confirmed:
                appointment_info = extract_appointment_info(full_history)
                save_appointment_to_mongodb_and_sheets(user_phone, appointment_info, session_id, full_history)
                print(f"✅ Booking confirmed - saved to sheets")
            else:
                # Save as general query instead
                query_summary = extract_general_queries(full_history)
                save_general_query_to_sheets(user_phone, query_summary, session_id, full_history)
                print(f"📊 No booking - saved as general query")
            
            # Generate goodbye message in user's language before hanging up
            goodbye_messages = {
                'ta-IN': 'RK ஹாஸ்பிடலை அழைத்ததற்கு நன்றி. நல்ல நாளாக இருக்கட்டும்!',
                'hi-IN': 'RK हॉस्पिटल को कॉल करने के लिए धन्यवाद। आपका दिन शुभ हो!',
                'te-IN': 'RK హాస్పిటల్‌కు కాల్ చేసినందుకు ధన్యవాదాలు. మీ రోజు శుభంగా ఉండాలి!',
                'en-IN': 'Thank you for calling RK Hospital. Have a great day!'
            }
            goodbye_msg = goodbye_messages.get(session_lang, goodbye_messages['en-IN'])
            print(f"👋 Goodbye message: {goodbye_msg}")
            
            # Generate TTS for goodbye and play it
            goodbye_audio = generate_tts_audio(goodbye_msg, session_lang)
            if goodbye_audio:
                response.play(goodbye_audio)
            
            response.hangup()
            if session_id:
                end_session(session_id)
            return Response(content=str(response), media_type="application/xml")
        
        # Continue conversation
        response.record(
            action=f'https://{config.NGROK_URL}/process_recording',
            max_length=15,
            timeout=3,
            play_beep=False,
            trim='trim-silence'
        )
        
        return Response(content=str(response), media_type="application/xml")
        
    except Exception as e:
        print(f"❌ Error in process_recording: {e}")
        import traceback
        traceback.print_exc()
        
        error_audio = generate_tts_audio("Sorry, please try again.", "en-IN")
        if error_audio:
            response.play(error_audio)
        response.record(
            action=f'https://{config.NGROK_URL}/process_recording',
            max_length=15,
            timeout=3
        )
        return Response(content=str(response), media_type="application/xml")


@app.post('/recording_status')
async def recording_status(request: Request):
    """Handle recording status callbacks."""
    form_data = await request.form()
    print(f"📊 Recording status: {dict(form_data)}")
    return {"status": "ok"}


# Keep legacy endpoints for backward compatibility
@app.post('/voice')
async def voice(request: Request):
    """Handle inbound calls - redirect to outbound_voice flow."""
    return await outbound_voice(request)


@app.post('/handle_speech')
async def handle_speech(request: Request):
    """Legacy endpoint - redirect to process_recording."""
    return await process_recording(request)


if __name__ == "__main__":
    print("=" * 60)
    print("🏥 RK Hospital Voice Agent - Real-time Mode")
    print("=" * 60)
    print("Using: Sarvam AI STT for accurate multilingual transcription")
    print("Languages: Hindi, Tamil, Telugu, English (auto-detect)")
    print("=" * 60)
    uvicorn.run(app, host="0.0.0.0", port=8000)
