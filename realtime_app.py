"""
Real-time Voice Agent with Twilio Media Streams + Sarvam WebSocket APIs
Achieves sub-1-second latency using streaming audio processing.

Architecture:
    Twilio (mu-law 8kHz) → WebSocket → Sarvam STT (streaming) → LLM → Sarvam TTS (streaming) → Twilio
"""
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
from fastapi.responses import Response, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from twilio.twiml.voice_response import VoiceResponse, Connect, Stream
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Dict, Any, Optional
import asyncio
import json
import base64
import time
import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
# Import configuration
import config
# Import modules
from modules.sarvam_realtime import SarvamRealtimeSTT, SarvamRealtimeTTS
from modules.audio_utils import (
    twilio_to_sarvam, 
    mp3_to_mulaw,
    pcm_to_wav,
    AudioBuffer, 
    SilenceDetector,
    audio_to_base64
)
from modules.llm_client import get_chatbot_response
from modules.mongodb import init_mongodb
import re


def detect_response_language(text: str) -> str:
    """
    Detect language from text content for correct TTS voice.
    Uses character ranges to identify Indian scripts.
    """
    if not text:
        return "en-IN"
    
    # Count characters in different scripts
    tamil_chars = len(re.findall(r'[\u0B80-\u0BFF]', text))
    hindi_chars = len(re.findall(r'[\u0900-\u097F]', text))
    telugu_chars = len(re.findall(r'[\u0C00-\u0C7F]', text))
    kannada_chars = len(re.findall(r'[\u0C80-\u0CFF]', text))
    malayalam_chars = len(re.findall(r'[\u0D00-\u0D7F]', text))
    
    # Find which script has most characters
    script_counts = {
        'ta-IN': tamil_chars,
        'hi-IN': hindi_chars,
        'te-IN': telugu_chars,
        'kn-IN': kannada_chars,
        'ml-IN': malayalam_chars
    }
    
    max_script = max(script_counts, key=script_counts.get)
    max_count = script_counts[max_script]
    
    # If significant Indian script content (>5 chars), use that language
    if max_count > 5:
        return max_script
    
    return "en-IN"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize on startup."""
    print("🚀 Initializing Real-time Voice Agent...")
    print("=" * 60)
    print("🎯 TARGET: Sub-1-second latency")
    print("📡 Mode: Twilio Media Streams + Sarvam WebSocket")
    print("=" * 60)
    init_mongodb()
    yield
    print("👋 Shutting down...")


# FastAPI app
app = FastAPI(
    title="Real-time Voice Agent",
    description="Sub-1s latency voice agent with Sarvam streaming APIs",
    version="4.1.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Active streaming sessions
streaming_sessions: Dict[str, Dict[str, Any]] = {}


scheduled_calls = {}
def to_utc(dt_str: str, timezone: str) -> datetime:
    if timezone not in ["Asia/Kolkata", "America/New_York"]:
        raise ValueError("Only IST and EST are supported")

    local_tz = ZoneInfo(timezone)
    local_dt = datetime.fromisoformat(dt_str)
    local_dt = local_dt.replace(tzinfo=local_tz)

    return local_dt.astimezone(ZoneInfo("UTC"))   

@app.post("/schedule_call")
async def schedule_call(payload: dict):
    """
    Schedule a one-time outbound call
    """
    phone_number = payload.get("phone_number")
    scheduled_at = payload.get("scheduled_at")
    timezone = payload.get("timezone")

    if not all([phone_number, scheduled_at, timezone]):
        return JSONResponse(
            status_code=400,
            content={"error": "phone_number, scheduled_at, timezone required"}
        )

    try:
        scheduled_utc = to_utc(scheduled_at, timezone)
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})

    schedule_id = str(uuid.uuid4())

    scheduled_calls[schedule_id] = {
        "id": schedule_id,
        "phone_number": phone_number,
        "scheduled_at": scheduled_utc,
        "status": "scheduled",
        "retry_count": 0,
        "max_retries": 3,
        "next_retry_at": None
    }

    return {
        "schedule_id": schedule_id,
        "scheduled_utc": scheduled_utc.isoformat(),
        "status": "scheduled"
    }

@app.post("/execute_scheduled_calls")
async def execute_scheduled_calls():
    now = datetime.utcnow().replace(tzinfo=ZoneInfo("UTC"))

    for schedule_id, call in list(scheduled_calls.items()):
        if call["status"] in ["completed", "failed"]:
            continue

        due = False

        if call["status"] == "scheduled" and call["scheduled_at"] <= now:
            due = True

        if call["status"] == "retrying" and call["next_retry_at"] <= now:
            due = True

        if not due:
            continue

        try:
            # trigger the same realtime pipeline
            from twilio.rest import Client
            client = Client(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN)

            twilio_call = client.calls.create(
                to=call["phone_number"],
                from_=config.TWILIO_PHONE_NUMBER,
                url=f"https://{config.NGROK_URL}/outbound_voice",
                status_callback=f"https://{config.NGROK_URL}/call_status",
                status_callback_event=["completed", "no-answer", "busy"]
            )

            call["status"] = "in-progress"
            call["call_sid"] = twilio_call.sid

        except Exception as e:
            call["retry_count"] += 1

            if call["retry_count"] >= call["max_retries"]:
                call["status"] = "failed"
            else:
                call["status"] = "retrying"
                call["next_retry_at"] = now + timedelta(minutes=5)

    return {"status": "ok"}

@app.get('/')
async def index():
    """Health check."""
    return {
        "status": "active",
        "service": "Real-time Voice Agent",
        "mode": "Twilio Media Streams + Sarvam WebSocket",
        "target_latency": "<1 second"
    }


@app.get('/health')
async def health():
    return {"status": "healthy", "mode": "realtime-streaming"}


@app.post('/voice')
@app.post('/outbound_voice')
async def handle_voice(request: Request):
    """
    Handle incoming/outbound call - Start Media Stream.
    Returns TwiML to connect caller to our WebSocket.
    """
    form_data = await request.form()
    call_sid = form_data.get('CallSid', '')
    caller = form_data.get('From', '')
    print("🔥 /make_call HIT 🔥")
    print(f"\n{'='*60}")
    print(f"📞 NEW CALL: {caller}")
    print(f"📞 CallSid: {call_sid}")
    print(f"{'='*60}\n")
    
    response = VoiceResponse()
    
    # Connect directly to Media Stream WebSocket
    # Our TTS will handle the greeting
    connect = Connect()
    stream = Stream(
        url=f"wss://{config.NGROK_URL}/media-stream",
        track="inbound_track"  # Receive caller's audio
    )
    # Add custom parameters
    stream.parameter(name="CallSid", value=call_sid)
    stream.parameter(name="Caller", value=caller)
    
    connect.append(stream)
    response.append(connect)
    
    return Response(content=str(response), media_type="application/xml")


@app.websocket('/media-stream')
async def media_stream_websocket(websocket: WebSocket):
    """
    Handle Twilio Media Stream WebSocket connection.
    This is where real-time audio streaming happens.
    """
    await websocket.accept()
    
    session_id = str(uuid.uuid4())[:8]
    call_sid = ""
    stream_sid = ""
    caller = ""
    
    # Session state
    session = {
        "id": session_id,
        "audio_buffer": AudioBuffer(target_duration_ms=100),
        "silence_detector": SilenceDetector(threshold=500, silence_duration_ms=700),
        "accumulated_audio": b"",
        "language": "en-IN",
        "conversation": [],
        "is_processing": False,
        "start_time": time.perf_counter(),
        "turn_count": 0
    }
    
    # Timing metrics
    timing = {
        "turn_start": None,
        "stt_start": None,
        "llm_start": None,
        "tts_start": None
    }
    
    print(f"🔌 WebSocket connected: {session_id}")
    
    try:
        async for message in websocket.iter_text():
            data = json.loads(message)
            event_type = data.get('event')
            
            if event_type == 'connected':
                print(f"✅ Media Stream connected")
                
            elif event_type == 'start':
                # Stream started - extract metadata
                start_data = data.get('start', {})
                stream_sid = start_data.get('streamSid', '')
                call_sid = start_data.get('callSid', '')
                
                # Get custom parameters
                custom_params = start_data.get('customParameters', {})
                caller = custom_params.get('Caller', '')
                
                session["call_sid"] = call_sid
                session["stream_sid"] = stream_sid
                session["caller"] = caller
                
                streaming_sessions[call_sid] = session
                
                print(f"🎙️ Stream started: {stream_sid}")
                print(f"📞 Call: {call_sid}, Caller: {caller}")
                
                # Send initial greeting via TTS
                asyncio.create_task(
                    send_greeting(websocket, stream_sid, session)
                )
                
            elif event_type == 'media':
                # Received audio chunk from caller
                if session["is_processing"]:
                    continue  # Skip while generating response
                
                media_data = data.get('media', {})
                payload = media_data.get('payload', '')
                
                if payload:
                    # Decode base64 mu-law audio
                    mulaw_audio = base64.b64decode(payload)
                    
                    # Add to buffer and get PCM when ready
                    pcm_chunk = session["audio_buffer"].add_chunk(mulaw_audio)
                    
                    if pcm_chunk:
                        # Accumulate PCM audio
                        session["accumulated_audio"] += pcm_chunk
                        
                        # Check for end of speech
                        if session["silence_detector"].process(pcm_chunk):
                            if len(session["accumulated_audio"]) > 1600:  # Min audio
                                # User stopped speaking - process
                                session["turn_count"] += 1
                                print(f"\n🎤 Speech ended (turn {session['turn_count']}), processing...")
                                timing["turn_start"] = time.perf_counter()
                                
                                asyncio.create_task(
                                    process_speech(
                                        websocket,
                                        stream_sid,
                                        session,
                                        timing
                                    )
                                )
                
            elif event_type == 'stop':
                print(f"🛑 Stream stopped")
                break
                
            elif event_type == 'mark':
                # Audio playback completed
                mark_name = data.get('mark', {}).get('name', '')
                print(f"✓ Playback mark: {mark_name}")
    
    except WebSocketDisconnect:
        print(f"🔌 WebSocket disconnected: {session_id}")
    except Exception as e:
        print(f"❌ WebSocket error: {e}")
        import traceback
        traceback.print_exc()
    finally:
        # Cleanup
        if call_sid in streaming_sessions:
            del streaming_sessions[call_sid]
        print(f"🧹 Session cleaned up: {session_id}")


async def send_greeting(websocket: WebSocket, stream_sid: str, session: dict):
    """Send initial greeting using Sarvam TTS."""
    greeting = "Hello! Welcome to RK Hospital. How can I help you today? You can speak in English, Hindi, Tamil, or Telugu."
    
    await send_tts_response(websocket, stream_sid, greeting, session, "en-IN")


async def process_speech(
    websocket: WebSocket,
    stream_sid: str,
    session: dict,
    timing: dict
):
    """
    Process user speech: STT → LLM → TTS
    This is the core real-time pipeline.
    """
    session["is_processing"] = True
    audio_data = session["accumulated_audio"]
    
    # Clear buffers for next utterance
    session["accumulated_audio"] = b""
    session["silence_detector"].reset()
    session["audio_buffer"].clear()
    
    try:
        # ⏱️ STT
        timing["stt_start"] = time.perf_counter()
        
        stt = SarvamRealtimeSTT(language="unknown")
        transcript = ""
        
        # Convert accumulated PCM to proper WAV format
        wav_audio = pcm_to_wav(audio_data, sample_rate=16000, sample_width=2)
        print(f"📦 Prepared WAV audio: {len(wav_audio)} bytes from {len(audio_data)} PCM bytes")
        
        if await stt.connect():
            await stt.send_audio(wav_audio, encoding="audio/wav")
            await stt.flush()
            
            result = await stt.receive()
            if result:
                transcript = result.transcript
                session["language"] = result.language_code or "en-IN"
            
            await stt.disconnect()
        
        stt_time = time.perf_counter() - timing["stt_start"]
        print(f"🎤 STT ({stt_time:.2f}s): '{transcript}'")
        
        if not transcript.strip():
            session["is_processing"] = False
            return
        
        # ⏱️ LLM
        timing["llm_start"] = time.perf_counter()
        
        # Get language name for LLM
        lang_names = {
            'en-IN': 'English', 'hi-IN': 'Hindi',
            'ta-IN': 'Tamil', 'te-IN': 'Telugu'
        }
        lang_name = lang_names.get(session["language"], "English")
        
        response = get_chatbot_response(
            query=transcript,
            user_phone=session.get("caller", ""),
            history=session["conversation"],
            user_language=session["language"],
            user_language_name=lang_name
        )
        
        llm_time = time.perf_counter() - timing["llm_start"]
        print(f"🤖 LLM ({llm_time:.2f}s): '{response[:100]}...'")
        
        # Update conversation history
        session["conversation"].append({"role": "user", "content": transcript})
        session["conversation"].append({"role": "assistant", "content": response})
        
        # ⏱️ TTS
        timing["tts_start"] = time.perf_counter()
        
        # Detect language from RESPONSE content (not user input)
        # This ensures Tamil/Hindi responses use correct TTS voice
        tts_language = detect_response_language(response)
        print(f"🌐 TTS language detected from response: {tts_language}")
        
        await send_tts_response(
            websocket, 
            stream_sid, 
            response, 
            session, 
            tts_language
        )
        
        tts_time = time.perf_counter() - timing["tts_start"]
        
        # ⏱️ Total timing
        total_time = time.perf_counter() - timing["turn_start"]
        
        print(f"\n{'='*50}")
        print(f"⏱ TURN {session['turn_count']} TIMING BREAKDOWN")
        print(f"{'='*50}")
        print(f"🎤 STT:   {stt_time:.2f}s")
        print(f"🧠 LLM:   {llm_time:.2f}s")
        print(f"🔊 TTS:   {tts_time:.2f}s")
        print(f"{'─'*50}")
        print(f"⏱ TOTAL: {total_time:.2f}s")
        print(f"{'='*50}\n")
        
    except Exception as e:
        print(f"❌ Error in process_speech: {e}")
        import traceback
        traceback.print_exc()
    finally:
        session["is_processing"] = False


async def send_tts_response(
    websocket: WebSocket,
    stream_sid: str,
    text: str,
    session: dict,
    language: str = "en-IN"
):
    """
    Send TTS audio back to Twilio via Media Stream.
    Uses Sarvam streaming TTS, converts MP3 to mulaw for Twilio.
    """
    # Map language to speaker (Sarvam TTS voices)
    speakers = {
        'en-IN': 'anushka',
        'hi-IN': 'manisha',
        'ta-IN': 'anushka',
        'te-IN': 'anushka',
        'kn-IN': 'anushka',
        'ml-IN': 'anushka',
        'mr-IN': 'anushka',
        'gu-IN': 'anushka',
        'bn-IN': 'anushka'
    }
    speaker = speakers.get(language, 'anushka')
    
    print(f"🔊 TTS config: language={language}, speaker={speaker}")
    
    tts = SarvamRealtimeTTS(language=language, speaker=speaker)
    
    first_chunk_time = None
    chunks_sent = 0
    
    try:
        if await tts.connect():
            await tts.send_text(text)
            await tts.flush()
            
            # Get all audio chunks (MP3 format from Sarvam)
            audio_chunks = await tts.receive_all()
            
            if audio_chunks:
                # Combine all MP3 chunks
                combined_mp3 = b"".join(audio_chunks)
                print(f"📦 Combined MP3 audio: {len(combined_mp3)} bytes")
                
                # Convert MP3 to mulaw for Twilio
                mulaw_audio = mp3_to_mulaw(combined_mp3)
                print(f"🔄 Converted to mulaw: {len(mulaw_audio)} bytes")
                
                if mulaw_audio:
                    first_chunk_time = time.perf_counter()
                    
                    # Send to Twilio in chunks (max ~32KB per message recommended)
                    chunk_size = 16000  # ~2 seconds of audio at 8kHz
                    for i in range(0, len(mulaw_audio), chunk_size):
                        chunk = mulaw_audio[i:i + chunk_size]
                        
                        media_message = {
                            "event": "media",
                            "streamSid": stream_sid,
                            "media": {
                                "payload": audio_to_base64(chunk)
                            }
                        }
                        
                        await websocket.send_json(media_message)
                        chunks_sent += 1
                    
                    print(f"✅ Sent {chunks_sent} audio chunks to Twilio")
            
            await tts.disconnect()
        
        # Send mark to know when playback completes
        mark_message = {
            "event": "mark",
            "streamSid": stream_sid,
            "mark": {
                "name": f"response_{int(time.time())}"
            }
        }
        await websocket.send_json(mark_message)
        
        if first_chunk_time:
            latency = (first_chunk_time - session.get("start_time", first_chunk_time)) * 1000
            print(f"⏱️ First audio chunk latency: {latency:.0f}ms")
    
    except Exception as e:
        print(f"❌ Error sending TTS: {e}")


@app.get('/make_call')
@app.post('/make_call')
async def make_call(request: Request):
    """Initiate outbound call with Media Streams."""
    from twilio.rest import Client
    
    # Get phone number from query params or form data
    phone_number = request.query_params.get('phone_number')
    if not phone_number:
        form = await request.form()
        phone_number = form.get('phone_number')
    
    if not phone_number:
        return JSONResponse(
            status_code=400,
            content={"error": "phone_number is required"}
        )
    
    try:
        client = Client(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN)
        
        call = client.calls.create(
            to=phone_number,
            from_=config.TWILIO_PHONE_NUMBER,
            url=f"https://{config.NGROK_URL}/outbound_voice",
            status_callback=f"https://{config.NGROK_URL}/call_status",
            status_callback_event=['initiated', 'ringing', 'answered', 'completed']
        )
        
        print(f"📞 Call initiated: {call.sid}")
        
        return {
            "message": f"Call initiated to {phone_number}",
            "call_sid": call.sid,
            "status": call.status
        }
        
    except Exception as e:
        print(f"❌ Error initiating call: {e}")
        return JSONResponse(
            status_code=500,
            content={"error": str(e)}
        )


@app.post('/call_status')
async def call_status(request: Request):
    form = await request.form()
    call_sid = form.get("CallSid")
    status = form.get("CallStatus")

    for call in scheduled_calls.values():
        if call.get("call_sid") == call_sid:
            if status in ["no-answer", "busy"]:
                call["retry_count"] += 1
                if call["retry_count"] < call["max_retries"]:
                    call["status"] = "retrying"
                    call["next_retry_at"] = (
                        datetime.utcnow().replace(tzinfo=ZoneInfo("UTC"))
                        + timedelta(minutes=5)
                    )
                else:
                    call["status"] = "failed"

            elif status == "completed":
                call["status"] = "completed"

    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn
    print("=" * 60)
    print("🚀 REAL-TIME VOICE AGENT")
    print("=" * 60)
    print("Mode: Twilio Media Streams + Sarvam WebSocket APIs")
    print("Target: Sub-1-second latency")
    print("=" * 60)
    uvicorn.run(app, host="0.0.0.0", port=7000)