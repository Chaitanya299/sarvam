"""
Sarvam AI Speech Module
Provides STT (Speech-to-Text) and TTS (Text-to-Speech) functionality using Sarvam AI APIs.
Supports both non-streaming (batch) and streaming modes.
"""
import os
import base64
import requests
import time
from typing import Optional, Generator, Dict, Any
from pathlib import Path
import config

# Global timing metrics storage for current turn
_timing_metrics = {
    'stt_api_time': 0.0,
    'tts_api_time': 0.0,
}

def get_speech_timing_metrics() -> Dict[str, float]:
    """Get the current timing metrics for speech operations."""
    return _timing_metrics.copy()

def reset_speech_timing_metrics():
    """Reset timing metrics for a new conversation turn."""
    global _timing_metrics
    _timing_metrics = {'stt_api_time': 0.0, 'tts_api_time': 0.0}


class SarvamSTTClient:
    """
    Sarvam AI Speech-to-Text client.
    Converts audio to text using Sarvam's STT models.
    """
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        api_url: Optional[str] = None,
        model: Optional[str] = None
    ):
        """
        Initialize Sarvam STT client.
        
        Args:
            api_key: Sarvam API key (defaults to config)
            api_url: Sarvam API base URL (defaults to config)
            model: STT model name (defaults to config)
        """
        self.api_key = api_key or config.SARVAM_API_KEY
        self.api_url = api_url or config.SARVAM_API_URL
        self.model = model or config.SARVAM_STT_MODEL
        
        if not self.api_key:
            raise ValueError("SARVAM_API_KEY must be set in environment or config")
    
    def transcribe_audio(
        self,
        audio_data: bytes,
        language: str = "auto",
        audio_format: str = "wav"
    ) -> Dict[str, Any]:
        """
        Transcribe audio to text using Sarvam AI STT API (multipart form).
        Supports auto language detection for Indian languages.
        
        Args:
            audio_data: Raw audio bytes
            language: Language code or "auto" for detection (default: auto)
            audio_format: Audio format (wav, mp3, etc.)
        
        Returns:
            Dictionary with transcript and metadata
        """
        try:
            import io
            
            headers = {
                "api-subscription-key": self.api_key
            }
            
            # Create file-like object for multipart upload
            audio_file = io.BytesIO(audio_data)
            audio_file.name = f"audio.{audio_format}"
            
            # Prepare multipart form data
            files = {
                "file": (f"audio.{audio_format}", audio_file, f"audio/{audio_format}")
            }
            
            data = {
                "model": "saarika:v2.5"  # Latest Sarvam STT model
            }
            
            # Language code: "unknown" for auto-detection
            if language == "auto":
                data["language_code"] = "unknown"
            else:
                data["language_code"] = language
            
            api_endpoint = f"{self.api_url}/speech-to-text"
            print(f"🎤 Calling Sarvam STT: {api_endpoint}")
            
            # ⏱️ TIMING: STT API call
            stt_api_start = time.perf_counter()
            response = requests.post(
                api_endpoint,
                headers=headers,
                files=files,
                data=data,
                timeout=30
            )
            stt_api_time = time.perf_counter() - stt_api_start
            _timing_metrics['stt_api_time'] = stt_api_time
            print(f"⏱️ STT API call: {stt_api_time:.3f}s")
            
            if response.status_code != 200:
                print(f"❌ Sarvam STT error: {response.status_code} - {response.text}")
                return {
                    "transcript": "",
                    "language": language,
                    "confidence": 0.0,
                    "error": response.text
                }
            
            result = response.json()
            detected_lang = result.get("language_code", language)
            transcript = result.get("transcript", "")
            
            print(f"✅ Sarvam STT result: '{transcript}' (lang: {detected_lang})")
            
            return {
                "transcript": transcript,
                "language": detected_lang if detected_lang else "hi-IN",
                "confidence": 0.95  # Sarvam doesn't return confidence, assume high
            }
            
        except requests.exceptions.RequestException as e:
            print(f"❌ Error in Sarvam STT request: {e}")
            return {
                "transcript": "",
                "language": language if language != "auto" else "hi-IN",
                "confidence": 0.0,
                "error": str(e)
            }
        except Exception as e:
            print(f"❌ Error processing Sarvam STT: {e}")
            return {
                "transcript": "",
                "language": language if language != "auto" else "hi-IN",
                "confidence": 0.0,
                "error": str(e)
            }
    
    def transcribe_file(
        self,
        file_path: str,
        language: str = "hi-IN"
    ) -> Dict[str, Any]:
        """
        Transcribe audio file to text.
        
        Args:
            file_path: Path to audio file
            language: Language code
        
        Returns:
            Dictionary with transcript and metadata
        """
        try:
            with open(file_path, 'rb') as f:
                audio_data = f.read()
            
            # Detect format from file extension
            audio_format = Path(file_path).suffix.lstrip('.')
            
            return self.transcribe_audio(audio_data, language, audio_format)
            
        except Exception as e:
            print(f"Error reading audio file: {e}")
            return {
                "transcript": "",
                "language": language,
                "confidence": 0.0,
                "error": str(e)
            }
    
    def transcribe_stream(
        self,
        audio_stream: Generator[bytes, None, None],
        language: str = "hi-IN"
    ) -> Generator[Dict[str, Any], None, None]:
        """
        Transcribe streaming audio (placeholder for future streaming support).
        
        Args:
            audio_stream: Generator yielding audio chunks
            language: Language code
        
        Yields:
            Partial transcripts as they become available
        """
        # TODO: Implement when Sarvam streaming API is available
        # For now, buffer and process as batch
        raise NotImplementedError(
            "Streaming STT not yet implemented. Use transcribe_audio() for now."
        )


class SarvamTTSClient:
    """
    Sarvam AI Text-to-Speech client.
    Converts text to natural-sounding speech using Sarvam's TTS models.
    """
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        api_url: Optional[str] = None,
        model: Optional[str] = None,
        voice: Optional[str] = None
    ):
        """
        Initialize Sarvam TTS client.
        
        Args:
            api_key: Sarvam API key (defaults to config)
            api_url: Sarvam API base URL (defaults to config)
            model: TTS model name (defaults to config)
            voice: Voice ID (defaults to config)
        """
        self.api_key = api_key or config.SARVAM_API_KEY
        self.api_url = api_url or config.SARVAM_API_URL
        self.model = model or config.SARVAM_TTS_MODEL
        self.voice = voice or config.SARVAM_TTS_VOICE
        
        if not self.api_key:
            raise ValueError("SARVAM_API_KEY must be set in environment or config")
    
    def synthesize(
        self,
        text: str,
        language: str = "en-IN",
        output_format: str = "mp3"
    ) -> Optional[bytes]:
        """
        Synthesize speech from text using Sarvam AI TTS API.
        
        Args:
            text: Text to convert to speech
            language: Language code (en-IN, hi-IN, ta-IN, te-IN, etc.)
            output_format: Audio format (mp3, wav, etc.)
        
        Returns:
            Audio bytes or None on error
        """
        try:
            headers = {
                "api-subscription-key": self.api_key,
                "Content-Type": "application/json"
            }
            
            # Sarvam API payload format (per docs: https://docs.sarvam.ai/api-reference-docs/text-to-speech)
            payload = {
                "text": text,  # Single text string
                "target_language_code": language,
                "speaker": self.voice,
                "pitch": 0,  # Pitch supported in bulbul:v2
                "pace": 1.0,  # Speed of speech (0.5-2.0)
                "loudness": 1.0,  # Keep at default for stability
                "speech_sample_rate": 22050,  # Higher quality for Twilio playback
                "enable_preprocessing": True,  # Handle numbers and dates
                "model": self.model  # Should be 'bulbul:v2'
            }
            
            api_endpoint = f"{self.api_url}/text-to-speech"
            print(f"🔊 Calling Sarvam TTS API: {api_endpoint}")
            
            # ⏱️ TIMING: TTS API call
            tts_api_start = time.perf_counter()
            response = requests.post(
                api_endpoint,
                json=payload,
                headers=headers,
                timeout=20  # Increased for reliability (no Twilio fallback)
            )
            tts_api_time = time.perf_counter() - tts_api_start
            _timing_metrics['tts_api_time'] = tts_api_time
            print(f"⏱️ TTS API call: {tts_api_time:.3f}s")
            
            if response.status_code != 200:
                print(f"❌ Sarvam TTS error: {response.status_code} - {response.text}")
                return None
                
            result = response.json()
            
            # Sarvam returns base64 encoded audio in 'audios' array
            if 'audios' in result and len(result['audios']) > 0:
                audio_base64 = result['audios'][0]
                return base64.b64decode(audio_base64)
            else:
                print(f"❌ No audio in Sarvam response: {result}")
                return None
                
        except requests.exceptions.RequestException as e:
            print(f"❌ Error in Sarvam TTS request: {e}")
            return None
        except Exception as e:
            print(f"❌ Error processing Sarvam TTS response: {e}")
            return None
    
    def synthesize_to_file(
        self,
        text: str,
        output_path: str,
        language: str = "hi-IN"
    ) -> bool:
        """
        Synthesize speech and save to file.
        
        Args:
            text: Text to convert to speech
            output_path: Path to save audio file
            language: Language code
        
        Returns:
            True if successful, False otherwise
        """
        try:
            # Detect format from file extension
            output_format = Path(output_path).suffix.lstrip('.')
            
            audio_data = self.synthesize(text, language, output_format)
            
            if audio_data:
                with open(output_path, 'wb') as f:
                    f.write(audio_data)
                return True
            
            return False
            
        except Exception as e:
            print(f"Error saving TTS audio: {e}")
            return False
    
    def synthesize_stream(
        self,
        text_stream: Generator[str, None, None],
        language: str = "hi-IN"
    ) -> Generator[bytes, None, None]:
        """
        Synthesize streaming audio from text stream (placeholder for future).
        
        Args:
            text_stream: Generator yielding text chunks
            language: Language code
        
        Yields:
            Audio chunks as they're generated
        """
        # TODO: Implement when Sarvam streaming API is available
        # For now, buffer and process as batch
        raise NotImplementedError(
            "Streaming TTS not yet implemented. Use synthesize() for now."
        )


# Convenience functions for backward compatibility with existing code
def synthesize_speech(text: str, filename: str = "response", language: str = None) -> Optional[str]:
    """
    Synthesizes speech using Sarvam AI and saves to static folder.
    
    Args:
        text: Text to convert to speech
        filename: Base filename (without extension)
        language: Language code (defaults to config.DEFAULT_LANGUAGE)
    
    Returns:
        Filename (without extension) if successful, None otherwise
    """
    try:
        # Use default language from config if not specified
        if language is None:
            language = getattr(config, 'DEFAULT_LANGUAGE', 'en-IN')
        
        tts_client = SarvamTTSClient()
        
        # Ensure static directory exists
        static_dir = Path('./static')
        static_dir.mkdir(exist_ok=True)
        
        output_path = static_dir / f"{filename}.mp3"
        
        print(f"🔊 Generating TTS for: {text[:50]}... (language: {language})")
        
        success = tts_client.synthesize_to_file(text, str(output_path), language=language)
        
        if success:
            print(f"✅ Audio saved to: {output_path}")
            return filename
        else:
            print(f"❌ TTS failed for text: {text[:50]}...")
            return None
        
    except Exception as e:
        print(f"❌ Error in synthesize_speech: {e}")
        return None


def transcribe_audio_file(file_path: str, language: str = None) -> str:
    """
    Transcribes audio file to text using Sarvam AI.
    
    Args:
        file_path: Path to audio file
        language: Language code (defaults to config.DEFAULT_LANGUAGE)
    
    Returns:
        Transcribed text
    """
    try:
        if language is None:
            language = getattr(config, 'DEFAULT_LANGUAGE', 'en-IN')
            
        stt_client = SarvamSTTClient()
        result = stt_client.transcribe_file(file_path, language)
        return result.get("transcript", "")
        
    except Exception as e:
        print(f"Error in transcribe_audio_file: {e}")
        return ""


def detect_language_from_text(text: str) -> str:
    """
    Detect language from text content based on script/characters used.
    Returns the appropriate Sarvam language code for TTS.
    
    Args:
        text: Text to analyze
        
    Returns:
        Language code (e.g., 'hi-IN', 'ta-IN', 'te-IN', 'en-IN')
    """
    if not text:
        return config.DEFAULT_LANGUAGE
    
    # Check for Indian language scripts
    hindi_chars = set('अआइईउऊएऐओऔकखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसहािीुूृेैोौंः्')
    tamil_chars = set('அஆஇஈஉஊஎஏஐஒஓஔகஙசஞடணதநபமயரலவழளறனாிீுூெேைொோௌ்')
    telugu_chars = set('అఆఇఈఉఊఋఎఏఐఒఓఔకఖగఘఙచఛజఝఞటఠడఢణతథదధనపఫబభమయరలవశషసహాిీుూృెేైొోౌ్')
    kannada_chars = set('ಅಆಇಈಉಊಋಎಏಐಒಓಔಕಖಗಘಙಚಛಜಝಞಟಠಡಢಣತಥದಧನಪಫಬಭಮಯರಲವಶಷಸಹಾಿೀುೂೃೆೇೈೊೋೌ್')
    malayalam_chars = set('അആഇഈഉഊഋഎഏഐഒഓഔകഖഗഘങചഛജഝഞടഠഡഢണതഥദധനപഫബഭമയരലവശഷസഹാിീുൂൃെേൈൊോൌ്')
    bengali_chars = set('অআইঈউঊঋএঐওঔকখগঘঙচছজঝঞটঠডঢণতথদধনপফবভমযরলশষসহািীুূৃেৈোৌ্')
    gujarati_chars = set('અઆઇઈઉઊઋએઐઓઔકખગઘઙચછજઝઞટઠડઢણતથદધનપફબભમયરલવશષસહાિીુૂૃેૈોૌ્')
    
    text_chars = set(text)
    
    # Count character matches for each language
    scores = {
        'hi-IN': len(text_chars & hindi_chars),
        'ta-IN': len(text_chars & tamil_chars),
        'te-IN': len(text_chars & telugu_chars),
        'kn-IN': len(text_chars & kannada_chars),
        'ml-IN': len(text_chars & malayalam_chars),
        'bn-IN': len(text_chars & bengali_chars),
        'gu-IN': len(text_chars & gujarati_chars),
    }
    
    # Find language with highest score
    max_score = max(scores.values())
    
    if max_score > 0:
        for lang, score in scores.items():
            if score == max_score:
                print(f"🌐 Detected language: {lang} (score: {score})")
                return lang
    
    # Default to Indian English if no Indian script detected
    print(f"🌐 No Indian script detected, using default: en-IN")
    return 'en-IN'
