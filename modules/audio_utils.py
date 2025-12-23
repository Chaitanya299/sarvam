"""
Audio Utilities for Real-time Voice Processing
Handles audio format conversion between Twilio (mu-law 8kHz) and Sarvam (PCM 16kHz).
"""
import struct
import io
import wave
from typing import Optional, Tuple
import base64

# Handle audioop deprecation in Python 3.13+
try:
    import audioop
except ImportError:
    import audioop_lts as audioop

# For MP3 decoding
from pydub import AudioSegment


# Twilio Media Streams sends mu-law encoded audio at 8kHz
TWILIO_SAMPLE_RATE = 8000
TWILIO_SAMPLE_WIDTH = 1  # 8-bit mu-law

# Sarvam expects PCM 16-bit at 16kHz
SARVAM_SAMPLE_RATE = 16000
SARVAM_SAMPLE_WIDTH = 2  # 16-bit PCM


def mp3_to_mulaw(mp3_data: bytes) -> bytes:
    """
    Convert MP3 audio to mu-law 8kHz for Twilio.
    
    Args:
        mp3_data: MP3 audio bytes
    
    Returns:
        mu-law encoded bytes at 8kHz
    """
    try:
        # Load MP3
        audio = AudioSegment.from_mp3(io.BytesIO(mp3_data))
        
        # Convert to mono, 8kHz, 16-bit PCM
        audio = audio.set_channels(1)
        audio = audio.set_frame_rate(8000)
        audio = audio.set_sample_width(2)  # 16-bit
        
        # Get raw PCM data
        pcm_data = audio.raw_data
        
        # Convert PCM to mu-law
        mulaw_data = audioop.lin2ulaw(pcm_data, 2)
        
        return mulaw_data
    except Exception as e:
        print(f"❌ Error converting MP3 to mulaw: {e}")
        import traceback
        traceback.print_exc()
        return b""


def mulaw_to_pcm(mulaw_data: bytes) -> bytes:
    """
    Convert mu-law encoded audio to PCM 16-bit.
    
    Args:
        mulaw_data: Raw mu-law bytes (8-bit)
    
    Returns:
        PCM 16-bit bytes
    """
    try:
        # Convert mu-law to linear PCM
        pcm_data = audioop.ulaw2lin(mulaw_data, 2)  # 2 = 16-bit output
        return pcm_data
    except Exception as e:
        print(f"❌ Error converting mu-law to PCM: {e}")
        return b""


def pcm_to_mulaw(pcm_data: bytes) -> bytes:
    """
    Convert PCM 16-bit audio to mu-law.
    
    Args:
        pcm_data: PCM 16-bit bytes
    
    Returns:
        mu-law encoded bytes (8-bit)
    """
    try:
        mulaw_data = audioop.lin2ulaw(pcm_data, 2)  # 2 = 16-bit input
        return mulaw_data
    except Exception as e:
        print(f"❌ Error converting PCM to mu-law: {e}")
        return b""


def resample(audio_data: bytes, from_rate: int, to_rate: int, sample_width: int = 2) -> bytes:
    """
    Resample audio from one sample rate to another.
    
    Args:
        audio_data: Input audio bytes
        from_rate: Source sample rate
        to_rate: Target sample rate
        sample_width: Bytes per sample (1=8-bit, 2=16-bit)
    
    Returns:
        Resampled audio bytes
    """
    try:
        if from_rate == to_rate:
            return audio_data
        
        # Calculate conversion ratio
        resampled, _ = audioop.ratecv(
            audio_data,
            sample_width,
            1,  # mono
            from_rate,
            to_rate,
            None
        )
        return resampled
    except Exception as e:
        print(f"❌ Error resampling audio: {e}")
        return audio_data


def sarvam_to_twilio(pcm_data: bytes, input_rate: int = 8000) -> bytes:
    """
    Convert Sarvam TTS output to Twilio format.
    Sarvam TTS outputs at 8kHz when configured → mu-law 8kHz for Twilio
    
    Args:
        pcm_data: PCM audio from Sarvam TTS
        input_rate: Sample rate of input (default 8kHz as we configure TTS for this)
    
    Returns:
        mu-law encoded audio at 8kHz for Twilio playback
    """
    # If input is not 8kHz, resample first
    if input_rate != TWILIO_SAMPLE_RATE:
        pcm_data = resample(pcm_data, input_rate, TWILIO_SAMPLE_RATE, sample_width=2)
    
    # Convert PCM to mu-law
    mulaw_data = pcm_to_mulaw(pcm_data)
    
    return mulaw_data


def create_wav_header(sample_rate: int = 16000, sample_width: int = 2, channels: int = 1) -> bytes:
    """
    Create a WAV file header.
    
    Args:
        sample_rate: Audio sample rate
        sample_width: Bytes per sample
        channels: Number of audio channels
    
    Returns:
        WAV header bytes (44 bytes)
    """
    byte_rate = sample_rate * channels * sample_width
    block_align = channels * sample_width
    
    # We'll use a placeholder for data size (will be updated later)
    data_size = 0
    file_size = 36 + data_size
    
    header = struct.pack(
        '<4sI4s4sIHHIIHH4sI',
        b'RIFF',
        file_size,
        b'WAVE',
        b'fmt ',
        16,  # Subchunk1Size for PCM
        1,   # AudioFormat (1 = PCM)
        channels,
        sample_rate,
        byte_rate,
        block_align,
        sample_width * 8,  # BitsPerSample
        b'data',
        data_size
    )
    
    return header


def pcm_to_wav(pcm_data: bytes, sample_rate: int = 16000, sample_width: int = 2) -> bytes:
    """
    Convert raw PCM data to WAV format.
    
    Args:
        pcm_data: Raw PCM bytes
        sample_rate: Audio sample rate
        sample_width: Bytes per sample
    
    Returns:
        Complete WAV file bytes
    """
    buffer = io.BytesIO()
    
    with wave.open(buffer, 'wb') as wav_file:
        wav_file.setnchannels(1)  # Mono
        wav_file.setsampwidth(sample_width)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(pcm_data)
    
    return buffer.getvalue()


def wav_to_pcm(wav_data: bytes) -> Tuple[bytes, int, int]:
    """
    Extract PCM data from WAV file.
    
    Args:
        wav_data: WAV file bytes
    
    Returns:
        Tuple of (pcm_data, sample_rate, sample_width)
    """
    buffer = io.BytesIO(wav_data)
    
    with wave.open(buffer, 'rb') as wav_file:
        sample_rate = wav_file.getframerate()
        sample_width = wav_file.getsampwidth()
        pcm_data = wav_file.readframes(wav_file.getnframes())
    
    return pcm_data, sample_rate, sample_width


def base64_to_audio(base64_audio: str) -> bytes:
    """
    Decode base64 encoded audio.
    
    Args:
        base64_audio: Base64 encoded audio string
    
    Returns:
        Raw audio bytes
    """
    return base64.b64decode(base64_audio)


def audio_to_base64(audio_data: bytes) -> str:
    """
    Encode audio data to base64.
    
    Args:
        audio_data: Raw audio bytes
    
    Returns:
        Base64 encoded string
    """
    return base64.b64encode(audio_data).decode('utf-8')


class AudioBuffer:
    """
    Buffer for accumulating audio chunks with automatic conversion.
    Useful for collecting Twilio audio before sending to STT.
    """
    
    def __init__(self, target_duration_ms: int = 100):
        """
        Initialize audio buffer.
        
        Args:
            target_duration_ms: Target buffer duration before flush (milliseconds)
        """
        self.buffer = b""
        self.target_duration_ms = target_duration_ms
        self.sample_rate = TWILIO_SAMPLE_RATE
        self.sample_width = TWILIO_SAMPLE_WIDTH
        self.target_sample_rate = SARVAM_SAMPLE_RATE
        
    def add_chunk(self, mulaw_chunk: bytes) -> Optional[bytes]:
        """
        Add mu-law audio chunk to buffer.
        Returns converted PCM data when buffer reaches target duration.
        
        Args:
            mulaw_chunk: mu-law encoded audio from Twilio
        
        Returns:
            Converted PCM data if buffer full, else None
        """
        self.buffer += mulaw_chunk
        
        # Calculate current duration
        # mu-law is 8-bit, so 1 byte = 1 sample
        samples = len(self.buffer)
        duration_ms = (samples / self.sample_rate) * 1000
        
        if duration_ms >= self.target_duration_ms:
            # Convert mu-law to PCM and resample
            pcm_data = mulaw_to_pcm(self.buffer)
            if self.sample_rate != self.target_sample_rate:
                pcm_data = resample(pcm_data, 
                                 from_rate=self.sample_rate, 
                                 to_rate=self.target_sample_rate,
                                 sample_width=2)  # 16-bit
            self.buffer = b""
            return pcm_data
        
        return None
    
    def flush(self) -> Optional[bytes]:
        """
        Flush remaining audio in buffer.
        
        Returns:
            Converted PCM data if buffer has content, else None
        """
        if self.buffer:
            pcm_data = mulaw_to_pcm(self.buffer)
            if self.sample_rate != self.target_sample_rate:
                pcm_data = resample(pcm_data,
                                 from_rate=self.sample_rate,
                                 to_rate=self.target_sample_rate,
                                 sample_width=2)  # 16-bit
            self.buffer = b""
            return pcm_data
        return None
    
    def clear(self):
        """Clear the buffer."""
        self.buffer = b""
    
    @property
    def duration_ms(self) -> float:
        """Current buffer duration in milliseconds."""
        samples = len(self.buffer)
        return (samples / self.sample_rate) * 1000


class SilenceDetector:
    """
    Simple Voice Activity Detection (VAD) using energy threshold.
    Detects when user stops speaking based on audio energy levels.
    """
    
    def __init__(
        self,
        threshold: int = 500,
        silence_duration_ms: int = 700,
        sample_rate: int = SARVAM_SAMPLE_RATE  # Default to Sarvam's 16kHz
    ):
        """
        Initialize silence detector.
        
        Args:
            threshold: Energy threshold below which audio is considered silence
            silence_duration_ms: Duration of silence to trigger end-of-speech
            sample_rate: Audio sample rate (default 16kHz for PCM from twilio_to_sarvam)
        """
        self.threshold = threshold
        self.silence_duration_ms = silence_duration_ms
        self.sample_rate = sample_rate
        self.silence_samples = 0
        self.speech_detected = False
        
    def process(self, pcm_data: bytes) -> bool:
        """
        Process audio chunk and detect end of speech.
        
        Args:
            pcm_data: PCM 16-bit audio chunk
        
        Returns:
            True if end of speech detected (silence after speech)
        """
        # Calculate RMS energy
        try:
            rms = audioop.rms(pcm_data, 2)  # 2 = 16-bit samples
        except:
            return False
        
        is_silence = rms < self.threshold
        
        if not is_silence:
            # Speech detected
            self.speech_detected = True
            self.silence_samples = 0
            return False
        
        if self.speech_detected:
            # Accumulate silence after speech
            samples_in_chunk = len(pcm_data) // 2  # 16-bit = 2 bytes per sample
            self.silence_samples += samples_in_chunk
            
            # Calculate silence duration
            silence_duration = (self.silence_samples / self.sample_rate) * 1000
            
            if silence_duration >= self.silence_duration_ms:
                # End of speech detected
                return True
        
        return False
    
    def reset(self):
        """Reset detector state for new utterance."""
        self.silence_samples = 0
        self.speech_detected = False
