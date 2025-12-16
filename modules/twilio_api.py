"""
Twilio API Module
Handles Twilio call management including inbound/outbound calls and TwiML generation.
Prepared for future streaming media integration.
"""
from twilio.twiml.voice_response import VoiceResponse, Gather
from twilio.rest import Client
from typing import Dict, Any
from datetime import datetime
import config
from .mongodb import has_interacted_before
from .agent_tools import get_or_create_session
from .speech import synthesize_speech

# Initialize Twilio client
twilio_client = Client(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN)


def handle_incoming_call(request_body):
    """
    Handle incoming Twilio call (legacy Flask version).
    Use handle_incoming_call_fastapi() for FastAPI applications.
    
    Args:
        request_body: Twilio request parameters
    
    Returns:
        TwiML response string
    """
    response = VoiceResponse()
    
    caller_phone = request_body.get('From', '')
    call_sid = request_body.get('CallSid', '')
    
    # Check if user has registered/interacted before
    if not has_interacted_before(caller_phone):
        # Play registration/welcome message
        audio_url = f"https://{config.NGROK_URL}/static/incomming_alert.mp3"
        response.play(audio_url)
        return str(response)
    
    # Create session for this call
    session_id = get_or_create_session(caller_phone, call_sid)
    
    # Play greeting
    audio_url = f"https://{config.NGROK_URL}/static/response.mp3"
    response.play(audio_url)
    
    # Start gathering speech input
    gather = Gather(
        input='speech',
        action=f'https://{config.NGROK_URL}/handle_speech1',
        timeout=10,
        speechTimeout='auto'
    )
    response.append(gather)
    
    return str(response)


def handle_incoming_call_fastapi(request_body: Dict[str, Any]) -> str:
    """
    Handle incoming Twilio call for FastAPI - Hospital Appointment Booking.
    
    Args:
        request_body: Dictionary of form data from Twilio
    
    Returns:
        TwiML response as string
    """
    response = VoiceResponse()
    
    caller_phone = request_body.get('From', '')
    call_sid = request_body.get('CallSid', '')
    
    # Create session for this call
    session_id = get_or_create_session(caller_phone, call_sid)
    
    # Welcome greeting for RK Hospital (multilingual with Sarvam TTS)
    greeting = f"Hello! Welcome to {config.HOSPITAL_NAME}. I'm your AI assistant here to help you book an appointment. May I have your full name please?"
    
    # Try Sarvam TTS first for multilingual support
    audio_filename = synthesize_speech(
        text=greeting,
        filename=f"greeting_{call_sid}_{datetime.now().strftime('%H%M%S')}",
        language=config.DEFAULT_LANGUAGE
    )
    
    if audio_filename:
        audio_url = f"https://{config.NGROK_URL}/static/{audio_filename}.mp3"
        print(f"🔊 Playing greeting from: {audio_url}")
        response.play(audio_url)
    else:
        # Fallback to Twilio TTS (Indian English voice)
        print("⚠️ Sarvam TTS failed for greeting, using Twilio TTS fallback")
        response.say(greeting, voice='Polly.Aditi', language='en-IN')
    
    # Start gathering speech input with Indian English recognition
    gather = Gather(
        input='speech',
        action=f'https://{config.NGROK_URL}/handle_speech',
        timeout=10,
        speechTimeout='auto',
        language='en-IN'  # Indian English for better recognition
    )
    response.append(gather)
    
    # Fallback if no speech detected
    response.say("I didn't hear anything. Please call back when you're ready.", voice='Polly.Aditi', language='en-IN')
    
    return str(response)


def initiate_call(phone_number: str) -> str:
    """
    Initiate an outbound call to a phone number.
    Uses URL-based webhook for natural conversation flow.
    
    Args:
        phone_number: Phone number to call (E.164 format)
    
    Returns:
        Status message
    """
    try:
        to_number = phone_number
        
        # Create session before making call
        session_id = get_or_create_session(phone_number, None)
        
        # Use webhook URL instead of inline TwiML for better control
        # The /outbound_voice endpoint will handle the greeting
        webhook_url = f"https://{config.NGROK_URL}/outbound_voice"
        
        # Initiate the call with webhook URL
        call = twilio_client.calls.create(
            url=webhook_url,
            to=to_number,
            from_=config.TWILIO_PHONE_NUMBER,
            method='POST'
        )
        
        print(f"📞 Call initiated to {to_number}, SID: {call.sid}")
        
        # Update session with call SID
        if session_id and call.sid:
            from .mongodb import update_session
            update_session(session_id, {"call_sid": call.sid})
        
        return f"Call initiated successfully. SID: {call.sid}"
        
    except Exception as e:
        print(f"Error initiating call: {e}")
        return f"Call failed: {str(e)}"
        return f"Call failed: {str(e)}"


def generate_media_stream_twiml(websocket_url: str) -> str:
    """
    Generate TwiML for Twilio Media Streams (future streaming implementation).
    
    Args:
        websocket_url: WebSocket endpoint URL for media stream
    
    Returns:
        TwiML response string
    """
    response = VoiceResponse()
    
    response.say("Connecting you to our AI assistant. Please hold.")
    
    # Start media stream to WebSocket
    response.start().stream(
        url=websocket_url,
        track='both_tracks'  # Send both inbound and outbound audio
    )
    
    # Keep the call alive
    response.pause(length=60)
    
    return str(response)


def handle_media_stream_websocket(websocket):
    """
    Handle Twilio Media Stream WebSocket connection (future implementation).
    This will enable real-time streaming: audio -> STT -> LLM -> TTS -> audio
    
    Flow:
    1. Receive audio chunks from Twilio
    2. Stream to Sarvam STT
    3. On partial/final transcript, send to LLM
    4. Stream LLM response to Sarvam TTS
    5. Stream audio back to Twilio
    
    Args:
        websocket: WebSocket connection object
    """
    # TODO: Implement streaming audio pipeline
    # This is a placeholder for future streaming implementation
    pass




