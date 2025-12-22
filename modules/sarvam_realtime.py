"""
Sarvam AI Real-time Streaming Clients
Uses the official sarvamai SDK for streaming STT and TTS.
"""
import asyncio
import base64
import time
from typing import Optional, List
from dataclasses import dataclass

from sarvamai import AsyncSarvamAI
import config


@dataclass
class STTResult:
    """Result from real-time STT"""
    transcript: str
    is_final: bool
    language_code: Optional[str] = None
    latency_ms: Optional[float] = None


@dataclass
class TTSChunk:
    """Audio chunk from real-time TTS"""
    audio_data: bytes
    is_final: bool
    latency_ms: Optional[float] = None


class SarvamRealtimeSTT:
    """
    Real-time Speech-to-Text using Sarvam SDK.
    """
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        language: str = "en-IN",
        model: str = "saarika:v2.5",
        sample_rate: int = 16000
    ):
        self.api_key = api_key or config.SARVAM_API_KEY
        self.language = language if language != "unknown" else "en-IN"
        self.model = model
        self.sample_rate = sample_rate
        self.client: Optional[AsyncSarvamAI] = None
        self._ws_context = None
        self.ws = None
        self._start_time: Optional[float] = None
        
    async def connect(self, max_retries: int = 3, retry_delay: float = 1.0) -> bool:
        """Establish connection to Sarvam STT with retry logic."""
        for attempt in range(1, max_retries + 1):
            try:
                if attempt > 1:
                    print(f"🔄 STT connection retry {attempt}/{max_retries}...")
                else:
                    print(f"🎤 Connecting to Sarvam STT...")
                    
                self._start_time = time.perf_counter()
                
                self.client = AsyncSarvamAI(api_subscription_key=self.api_key)
                
                self._ws_context = self.client.speech_to_text_streaming.connect(
                    language_code=self.language,
                    model=self.model,
                    sample_rate=self.sample_rate,
                    high_vad_sensitivity=True,
                    vad_signals=True,
                    flush_signal=True
                )
                
                # Add timeout for connection attempt
                self.ws = await asyncio.wait_for(
                    self._ws_context.__aenter__(),
                    timeout=15.0  # 15 second timeout for connection
                )
                
                connect_time = (time.perf_counter() - self._start_time) * 1000
                print(f"✅ Sarvam STT connected in {connect_time:.0f}ms")
                return True
                
            except (asyncio.TimeoutError, TimeoutError) as e:
                print(f"⏰ STT connection timeout (attempt {attempt}/{max_retries})")
                await self._cleanup_connection()
                if attempt < max_retries:
                    await asyncio.sleep(retry_delay)
                    
            except asyncio.CancelledError as e:
                print(f"🚫 STT connection cancelled (attempt {attempt}/{max_retries})")
                await self._cleanup_connection()
                if attempt < max_retries:
                    await asyncio.sleep(retry_delay)
                    
            except Exception as e:
                print(f"❌ Failed to connect to Sarvam STT (attempt {attempt}/{max_retries}): {e}")
                import traceback
                traceback.print_exc()
                await self._cleanup_connection()
                if attempt < max_retries:
                    await asyncio.sleep(retry_delay)
        
        print(f"❌ STT connection failed after {max_retries} attempts")
        return False
    
    async def _cleanup_connection(self) -> None:
        """Clean up failed connection attempt."""
        try:
            if self._ws_context:
                await self._ws_context.__aexit__(None, None, None)
        except:
            pass
        self.ws = None
        self._ws_context = None
        self.client = None
    
    async def send_audio(self, audio_data: bytes, encoding: str = "audio/wav") -> None:
        """Send audio to STT."""
        if not self.ws:
            print("⚠️ STT not connected")
            return
        
        try:
            audio_base64 = base64.b64encode(audio_data).decode('utf-8')
            print(f"📤 Sending {len(audio_data)} bytes of audio to STT...")
            
            await self.ws.transcribe(
                audio=audio_base64,
                encoding=encoding,
                sample_rate=self.sample_rate
            )
            print(f"✅ Audio sent to STT")
            
        except Exception as e:
            print(f"❌ Error sending audio to STT: {e}")
            import traceback
            traceback.print_exc()
    
    async def flush(self) -> None:
        """Send flush signal."""
        if not self.ws:
            return
        
        try:
            await self.ws.flush()
            print("📤 STT flush signal sent")
        except Exception as e:
            print(f"❌ Error sending flush: {e}")
    
    async def receive(self) -> Optional[STTResult]:
        """
        Receive transcription result.
        Continues listening until we get actual transcript data.
        """
        if not self.ws:
            return None
        
        try:
            print("⏳ Waiting for STT response...")
            
            async for message in self.ws:
                # Get message type
                msg_type = getattr(message, 'type', None)
                msg_data = getattr(message, 'data', None)
                
                print(f"📥 STT message type: {msg_type}")
                
                # Skip event messages (START_SPEECH, END_SPEECH)
                if msg_type == 'events':
                    signal = getattr(msg_data, 'signal_type', None) if msg_data else None
                    print(f"  📡 Event signal: {signal}")
                    
                    # Keep listening for actual data
                    if signal == 'END_SPEECH':
                        print("  🔇 End of speech detected, waiting for transcript...")
                    continue
                
                # This is the actual transcript data
                if msg_type == 'data':
                    transcript = getattr(msg_data, 'transcript', '') if msg_data else ''
                    language = getattr(msg_data, 'language_code', self.language) if msg_data else self.language
                    
                    print(f"  📝 Transcript: '{transcript}'")
                    print(f"  🌐 Language: {language}")
                    
                    latency = None
                    if self._start_time:
                        latency = (time.perf_counter() - self._start_time) * 1000
                    
                    return STTResult(
                        transcript=transcript,
                        is_final=True,
                        language_code=language,
                        latency_ms=latency
                    )
                
                # Handle dict responses (fallback)
                if isinstance(message, dict):
                    if message.get('type') == 'data' or 'transcript' in message:
                        transcript = message.get('transcript', '')
                        return STTResult(
                            transcript=transcript,
                            is_final=True,
                            language_code=message.get('language_code', self.language),
                            latency_ms=None
                        )
            
            return None
            
        except asyncio.TimeoutError:
            print("⏰ STT timeout")
            return None
        except Exception as e:
            print(f"❌ Error receiving STT: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    async def disconnect(self) -> None:
        """Close connection."""
        if self._ws_context:
            try:
                await self._ws_context.__aexit__(None, None, None)
                print("🔌 Sarvam STT disconnected")
            except:
                pass
        self.ws = None
        self._ws_context = None
        self.client = None


class SarvamRealtimeTTS:
    """
    Real-time Text-to-Speech using Sarvam SDK.
    Note: SDK outputs mp3 by default, we convert to mulaw for Twilio.
    """
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        language: str = "en-IN",
        speaker: str = "anushka",
        model: str = "bulbul:v2"
    ):
        self.api_key = api_key or config.SARVAM_API_KEY
        self.language = language
        self.speaker = speaker
        self.model = model
        self.client: Optional[AsyncSarvamAI] = None
        self._ws_context = None
        self.ws = None
        self._configured = False
        self._start_time: Optional[float] = None
        
    async def connect(self, max_retries: int = 3, retry_delay: float = 1.0) -> bool:
        """Establish connection to Sarvam TTS with retry logic."""
        for attempt in range(1, max_retries + 1):
            try:
                if attempt > 1:
                    print(f"🔄 TTS connection retry {attempt}/{max_retries}...")
                else:
                    print(f"🔊 Connecting to Sarvam TTS...")
                    
                self._start_time = time.perf_counter()
                
                self.client = AsyncSarvamAI(api_subscription_key=self.api_key)
                
                self._ws_context = self.client.text_to_speech_streaming.connect(
                    model=self.model,
                    send_completion_event=True
                )
                
                # Add timeout for connection attempt
                self.ws = await asyncio.wait_for(
                    self._ws_context.__aenter__(),
                    timeout=15.0  # 15 second timeout for connection
                )
                
                connect_time = (time.perf_counter() - self._start_time) * 1000
                print(f"✅ Sarvam TTS connected in {connect_time:.0f}ms")
                
                # Send configuration
                await self._send_config()
                
                return True
                
            except (asyncio.TimeoutError, TimeoutError) as e:
                print(f"⏰ TTS connection timeout (attempt {attempt}/{max_retries})")
                await self._cleanup_connection()
                if attempt < max_retries:
                    await asyncio.sleep(retry_delay)
                    
            except asyncio.CancelledError as e:
                print(f"🚫 TTS connection cancelled (attempt {attempt}/{max_retries})")
                await self._cleanup_connection()
                if attempt < max_retries:
                    await asyncio.sleep(retry_delay)
                    
            except Exception as e:
                print(f"❌ Failed to connect to Sarvam TTS (attempt {attempt}/{max_retries}): {e}")
                import traceback
                traceback.print_exc()
                await self._cleanup_connection()
                if attempt < max_retries:
                    await asyncio.sleep(retry_delay)
        
        print(f"❌ TTS connection failed after {max_retries} attempts")
        return False
    
    async def _cleanup_connection(self) -> None:
        """Clean up failed connection attempt."""
        try:
            if self._ws_context:
                await self._ws_context.__aexit__(None, None, None)
        except:
            pass
        self.ws = None
        self._ws_context = None
        self.client = None
        self._configured = False
    
    async def _send_config(self) -> None:
        """Send TTS configuration."""
        if not self.ws:
            return
        
        try:
            # Configure TTS - SDK outputs mp3/wav by default
            # We'll convert to mulaw later
            await self.ws.configure(
                target_language_code=self.language,
                speaker=self.speaker,
                pitch=0.0,
                pace=1.0
            )
            self._configured = True
            print(f"⚙️ TTS configured: {self.language}, {self.speaker}")
        except Exception as e:
            print(f"❌ Error configuring TTS: {e}")
            import traceback
            traceback.print_exc()
    
    async def send_text(self, text: str) -> None:
        """Send text for synthesis."""
        if not self.ws:
            print("⚠️ TTS not connected")
            return
        
        if not self._configured:
            await self._send_config()
        
        try:
            await self.ws.convert(text)
            print(f"📤 Sent text to TTS: {text[:50]}...")
        except Exception as e:
            print(f"❌ Error sending text: {e}")
    
    async def flush(self) -> None:
        """Send flush signal."""
        if not self.ws:
            return
        
        try:
            await self.ws.flush()
            print("📤 TTS flush signal sent")
        except Exception as e:
            print(f"❌ Error flushing: {e}")
    
    async def receive_all(self) -> List[bytes]:
        """
        Receive all audio chunks until completion.
        Returns list of raw audio bytes (mp3 format from SDK).
        """
        if not self.ws:
            return []
        
        audio_chunks = []
        chunk_count = 0
        
        try:
            print("⏳ Receiving TTS audio chunks...")
            
            async for message in self.ws:
                # Check if it's an AudioOutput object
                if hasattr(message, 'data') and hasattr(message.data, 'audio'):
                    audio_b64 = message.data.audio
                    audio_data = base64.b64decode(audio_b64)
                    audio_chunks.append(audio_data)
                    chunk_count += 1
                    print(f"  📦 Audio chunk {chunk_count}: {len(audio_data)} bytes")
                
                # Check for completion event
                elif hasattr(message, 'data') and hasattr(message.data, 'event_type'):
                    if message.data.event_type == "final":
                        print("✅ TTS generation complete")
                        break
                
                # Handle dict responses
                elif isinstance(message, dict):
                    if "audio" in message:
                        audio_data = base64.b64decode(message["audio"])
                        audio_chunks.append(audio_data)
                        chunk_count += 1
                    elif message.get("event_type") == "final":
                        break
            
            print(f"📊 Total TTS chunks received: {chunk_count}")
            return audio_chunks
            
        except Exception as e:
            print(f"❌ Error receiving TTS: {e}")
            import traceback
            traceback.print_exc()
            return audio_chunks
    
    async def disconnect(self) -> None:
        """Close connection."""
        if self._ws_context:
            try:
                await self._ws_context.__aexit__(None, None, None)
                print("🔌 Sarvam TTS disconnected")
            except:
                pass
        self.ws = None
        self._ws_context = None
        self.client = None
        self._configured = False


# Simple helper functions
async def realtime_stt(
    audio_data: bytes,
    language: str = "en-IN",
    sample_rate: int = 16000
) -> str:
    """Transcribe audio using streaming STT."""
    stt = SarvamRealtimeSTT(language=language, sample_rate=sample_rate)
    
    if not await stt.connect():
        return ""
    
    try:
        await stt.send_audio(audio_data)
        await stt.flush()
        result = await stt.receive()
        return result.transcript if result else ""
    finally:
        await stt.disconnect()


async def realtime_tts(
    text: str,
    language: str = "en-IN",
    speaker: str = "anushka"
) -> bytes:
    """Synthesize speech - returns raw audio (mp3)."""
    tts = SarvamRealtimeTTS(language=language, speaker=speaker)
    
    if not await tts.connect():
        return b""
    
    try:
        await tts.send_text(text)
        await tts.flush()
        chunks = await tts.receive_all()
        return b"".join(chunks)
    finally:
        await tts.disconnect()
