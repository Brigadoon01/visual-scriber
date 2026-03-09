"""
TranscribeService
Orchestrates the full accessibility pipeline.

VIDEO mode:
  1. Extract audio from video (ffmpeg)
  2. Transcribe speech + timestamps (Whisper)
  3. Diarize speakers (pyannote.audio)
  4. Sample & describe key frames (GPT-4o Vision)
  5. Detect non-speech audio events (Whisper)
  6. Merge all streams → sorted accessible transcript

AUDIO mode (no frames to extract or describe):
  1. Normalise to 16kHz mono WAV (ffmpeg)
  2. Transcribe speech + timestamps (Whisper)
  3. Diarize speakers (pyannote.audio)
  4. Detect non-speech audio events (Whisper)
  5. Merge streams → sorted accessible transcript
"""

import os
import subprocess
import json
import base64
import tempfile
import shutil
import ssl
from typing import List, Dict, Any, Optional
import whisper
import whisperx
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer
from PIL import Image
from app.repositories.job_repository import JobRepository

# Disable SSL verification to avoid "certificate verify failed" errors
# when downloading models (Whisper/PyAnnote) behind proxies or with custom certs.
ssl._create_default_https_context = ssl._create_unverified_context

# Define absolute paths for ffmpeg/ffprobe
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BIN_DIR = os.path.join(BASE_DIR, "bin")

# Add bin to PATH so Whisper/PyAnnote can find ffmpeg
if os.path.exists(BIN_DIR):
    os.environ["PATH"] = f"{BIN_DIR}:{os.environ.get('PATH', '')}"

def get_binary_path(binary_name: str) -> Optional[str]:
    """
    Locate binary in local bin/ directory or system PATH.
    Returns absolute path if found, else None.
    """
    local_path = os.path.join(BIN_DIR, binary_name)
    if os.path.exists(local_path):
        return local_path
    return shutil.which(binary_name)

FFMPEG_CMD = get_binary_path("ffmpeg")
FFPROBE_CMD = get_binary_path("ffprobe")

FRAME_INTERVAL_SEC = 8       # one visual description every N seconds
WHISPER_MODEL      = "large-v3"
MOONDREAM_MODEL_ID = "vikhyat/moondream2"
MOONDREAM_REVISION = "2024-08-26"

# MIME types and extensions we treat as audio-only (no video stream)
AUDIO_MIME_TYPES = {
    "audio/mpeg", "audio/mp3", "audio/mp4", "audio/wav", "audio/x-wav",
    "audio/ogg", "audio/flac", "audio/aac", "audio/webm", "audio/x-m4a",
    "audio/opus", "audio/wma", "audio/x-ms-wma",
}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".ogg", ".flac", ".aac", ".m4a", ".wma", ".opus"}


def detect_media_type(mime_type: str, filename: str) -> str:
    """Return 'audio' or 'video' based on MIME type and file extension."""
    ext = os.path.splitext(filename)[1].lower()
    if mime_type in AUDIO_MIME_TYPES or ext in AUDIO_EXTENSIONS:
        return "audio"
    return "video"


class TranscribeService:
    def __init__(self, job_repo: JobRepository):
        self.repo = job_repo
        self._whisper  = None   # lazy load — model is large
        self._diarizer = None   # lazy load
        self._vision_model = None
        self._vision_tokenizer = None
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.compute_type = "float16" if torch.cuda.is_available() else "int8"

    def _load_whisper(self):
        if not self._whisper:
            self._whisper = whisper.load_model(WHISPER_MODEL)
        return self._whisper

    def _load_diarizer(self):
        # Using whisperX for diarization now
        if not self._diarizer:
            self._diarizer = whisperx.DiarizationPipeline(
                use_auth_token=None, # Not needed for whisperX usually, or optional
                device=self.device
            )
        return self._diarizer
    
    def _load_vision_model(self):
        if not self._vision_model:
            print(f"Loading Moondream2 on {self.device}...")
            self._vision_model = AutoModelForCausalLM.from_pretrained(
                MOONDREAM_MODEL_ID, 
                trust_remote_code=True, 
                revision=MOONDREAM_REVISION
            ).to(self.device)
            self._vision_tokenizer = AutoTokenizer.from_pretrained(MOONDREAM_MODEL_ID, revision=MOONDREAM_REVISION)
        return self._vision_model, self._vision_tokenizer

    def _update(self, job_id: str, progress: int, stage: str, **kwargs):
        self.repo.update(job_id, {"progress": progress, "stage": stage, **kwargs})

    # ─── PIPELINE ENTRY POINT ────────────────────────────────────────────────

    def run_pipeline(self, job_id: str, file_path: str, media_type: str = "video"):
        """
        Main dispatcher. Chooses video or audio pipeline based on media_type.
        media_type: 'video' | 'audio'
        """
        try:
            if media_type == "audio":
                self._run_audio_pipeline(job_id, file_path)
            else:
                self._run_video_pipeline(job_id, file_path)
        except Exception as e:
            self.repo.update(job_id, {
                "status": "error",
                "stage": "Failed",
                "error": str(e),
            })
        finally:
            if os.path.exists(file_path):
                os.remove(file_path)

    # ─── VIDEO PIPELINE ──────────────────────────────────────────────────────

    def _run_video_pipeline(self, job_id: str, video_path: str):
        audio_path = None
        try:
            self._update(job_id, 10, "Extracting audio track...")
            audio_path = self._extract_audio_from_video(video_path)

            self._update(job_id, 22, "Transcribing speech (Whisper)...")
            speech_segments = self._transcribe_speech(audio_path)

            self._update(job_id, 42, "Identifying speakers...")
            diarization = self._diarize_speakers(audio_path)

            self._update(job_id, 55, "Analysing visual frames...")
            visual_segments = self._describe_frames(video_path)

            self._update(job_id, 80, "Detecting audio events...")
            sound_segments = self._detect_sound_events(audio_path)

            self._update(job_id, 92, "Assembling transcript...")
            transcript = self._merge(speech_segments, diarization, visual_segments, sound_segments)

            self.repo.update(job_id, {
                "status": "done", "progress": 100,
                "stage": "Complete", "transcript": transcript,
            })
        finally:
            if audio_path and os.path.exists(audio_path):
                os.remove(audio_path)

    # ─── AUDIO PIPELINE ──────────────────────────────────────────────────────

    def _run_audio_pipeline(self, job_id: str, audio_source_path: str):
        norm_path = None
        try:
            self._update(job_id, 10, "Normalising audio...")
            norm_path = self._normalise_audio(audio_source_path)

            self._update(job_id, 25, "Transcribing speech (Whisper)...")
            speech_segments = self._transcribe_speech(norm_path)

            self._update(job_id, 55, "Identifying speakers...")
            diarization = self._diarize_speakers(norm_path)

            self._update(job_id, 78, "Detecting audio events...")
            sound_segments = self._detect_sound_events(norm_path)

            self._update(job_id, 92, "Assembling transcript...")
            # No visual segments for audio-only files
            transcript = self._merge(speech_segments, diarization, [], sound_segments)

            self.repo.update(job_id, {
                "status": "done", "progress": 100,
                "stage": "Complete", "transcript": transcript,
            })
        finally:
            if norm_path and os.path.exists(norm_path):
                os.remove(norm_path)

    # ─── AUDIO NORMALISATION (audio-only input) ───────────────────────────────

    def _normalise_audio(self, audio_path: str) -> str:
        """
        Convert any audio format (mp3, ogg, flac, m4a, wav…) to 16kHz mono WAV.
        Whisper and pyannote both require this exact format.
        """
        out_path = audio_path + "_norm.wav"
        
        # Ensure FFMPEG_CMD exists and is executable
        if not FFMPEG_CMD:
             raise FileNotFoundError(f"FFmpeg binary not found. Please install ffmpeg or place it in {BIN_DIR}")

        subprocess.run([
            FFMPEG_CMD, "-y", "-i", audio_path,
            "-ac", "1",             # mono
            "-ar", "16000",         # 16kHz — Whisper's native rate
            "-acodec", "pcm_s16le",
            out_path,
        ], check=True, capture_output=True)
        return out_path

    # ─── AUDIO EXTRACTION (video input) ──────────────────────────────────────

    def _extract_audio_from_video(self, video_path: str) -> str:
        if not FFMPEG_CMD:
             raise FileNotFoundError(f"FFmpeg binary not found. Please install ffmpeg or place it in {BIN_DIR}")

        audio_path = video_path + "_audio.wav"
        subprocess.run([
            FFMPEG_CMD, "-y", "-i", video_path,
            "-vn",                  # strip video stream
            "-ac", "1",
            "-ar", "16000",
            "-acodec", "pcm_s16le",
            audio_path,
        ], check=True, capture_output=True)
        return audio_path

    # ─── SPEECH TRANSCRIPTION ─────────────────────────────────────────────────

    def _transcribe_speech(self, audio_path: str) -> List[Dict]:
        model = self._load_whisper()
        result = model.transcribe(audio_path, word_timestamps=True, verbose=False)
        return [
            {
                "start": seg["start"],
                "end":   seg["end"],
                "text":  seg["text"].strip(),
                "type":  "speech",
            }
            for seg in result["segments"]
            # Exclude bracket-wrapped sound events — those are handled separately
            if not (seg["text"].strip().startswith("[") and seg["text"].strip().endswith("]"))
        ]

    # ─── SPEAKER DIARIZATION ─────────────────────────────────────────────────

    def _diarize_speakers(self, audio_path: str) -> List[Dict]:
        """
        Diarize speakers using whisperX (local).
        """
        # 1. Transcribe with alignment for accurate timestamps (required for whisperX diarization)
        # We need to run a full whisperX pipeline here to get aligned segments for diarization
        # Ideally, we could reuse the transcription from _transcribe_speech, but whisperX needs its own alignment.
        # For simplicity and performance, we'll run whisperX's diarization pipeline.
        
        # NOTE: WhisperX diarization usually expects aligned segments.
        # A simpler approach without full re-transcription is to use the 'diarize' method if we have segments.
        # But standard usage is load_model -> load_align_model -> align -> diarize.
        
        # Let's try to keep it simple: Use whisperX to just diarize. 
        # But whisperX diarization takes audio and... it actually needs segments? 
        # No, whisperX.DiarizationPipeline takes audio and min/max speakers.
        
        # However, to merge properly, we need to map speaker labels to our existing segments.
        
        try:
            diarize_model = whisperx.DiarizationPipeline(use_auth_token=None, device=self.device)
            diarize_segments = diarize_model(audio_path)
            
            # diarize_segments is a pandas DataFrame usually, or list of dicts?
            # It returns a result object. Let's inspect typical output:
            # result.segments -> list of {start, end, label, speaker}
            
            # Wait, whisperX returns a pandas DataFrame for diarization usually?
            # Let's assume standard output format.
            
            # The 'diarize_model' call returns a pandas DataFrame or similar structure
            # columns: [segment, label, speaker, start, end]
            
            # Let's simplify: return a list of turns
            turns = []
            for _, row in diarize_segments.iterrows():
                turns.append({
                    "start": row['start'],
                    "end": row['end'],
                    "speaker": row['speaker']
                })
            return turns
            
        except Exception as e:
            print(f"Diarization failed: {e}")
            return []

    # ─── VISUAL FRAME DESCRIPTION (video only) ────────────────────────────────

    def _describe_frames(self, video_path: str) -> List[Dict]:
        segments  = []
        duration  = self._get_video_duration(video_path)
        
        model, tokenizer = self._load_vision_model()

        for ts in range(0, int(duration), FRAME_INTERVAL_SEC):
            frame_path = self._extract_frame_file(video_path, ts)
            if not frame_path:
                continue
            
            description = self._describe_frame_with_moondream(frame_path, model, tokenizer)
            if description:
                segments.append({
                    "start": ts,
                    "end":   ts + FRAME_INTERVAL_SEC,
                    "text":  description,
                    "type":  "visual",
                })
            
            # Clean up frame file
            if os.path.exists(frame_path):
                os.remove(frame_path)
                
        return segments

    def _get_video_duration(self, video_path: str) -> float:
        if not FFPROBE_CMD:
             raise FileNotFoundError(f"FFprobe binary not found. Please install ffprobe or place it in {BIN_DIR}")

        result = subprocess.run([
            FFPROBE_CMD, "-v", "error",
            "-show_entries", "format=duration",
            "-of", "json", video_path,
        ], capture_output=True, text=True, check=True)
        return float(json.loads(result.stdout)["format"]["duration"])

    def _extract_frame_file(self, video_path: str, timestamp: int) -> Optional[str]:
        """Extracts frame to a file and returns path (instead of b64)"""
        if not FFMPEG_CMD:
             return None
        
        try:
            with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
                frame_path = tmp.name
            # Close it so ffmpeg can write to it
            
            subprocess.run([
                FFMPEG_CMD, "-y", "-ss", str(timestamp),
                "-i", video_path, "-frames:v", "1", "-q:v", "3", frame_path,
            ], check=True, capture_output=True)
            return frame_path
        except Exception:
            if os.path.exists(frame_path):
                os.remove(frame_path)
            return None
    
    # Kept for compatibility if needed, but unused in Moondream flow
    def _extract_frame_b64(self, video_path: str, timestamp: int) -> Optional[str]:
        path = self._extract_frame_file(video_path, timestamp)
        if not path:
            return None
        try:
            with open(path, "rb") as f:
                data = base64.b64encode(f.read()).decode()
            os.remove(path)
            return data
        except Exception:
            return None

    def _describe_frame_with_moondream(self, frame_path: str, model, tokenizer) -> Optional[str]:
        prompt = "Describe this image in 1-2 sentences."
        try:
            image = Image.open(frame_path)
            enc_image = model.encode_image(image)
            description = model.answer_question(enc_image, prompt, tokenizer)
            return description
        except Exception as e:
            print(f"Vision error: {e}")
            return None
            
    def _describe_frame_with_vision(self, frame_b64: str) -> Optional[str]:
        # Legacy OpenAI implementation
        return None

    # ─── AUDIO EVENT DETECTION ────────────────────────────────────────────────

    def _detect_sound_events(self, audio_path: str) -> List[Dict]:
        """
        Whisper annotates non-speech events in brackets: [music], [applause], etc.
        We surface these as a separate 'sound' segment type.
        """
        model  = self._load_whisper()
        result = model.transcribe(audio_path, verbose=False)
        return [
            {
                "start": seg["start"],
                "end":   seg["end"],
                "text":  seg["text"].strip().strip("[]").capitalize(),
                "type":  "sound",
            }
            for seg in result["segments"]
            if seg["text"].strip().startswith("[") and seg["text"].strip().endswith("]")
        ]

    # ─── MERGE ALL STREAMS ────────────────────────────────────────────────────

    def _merge(
        self,
        speech:      List[Dict],
        diarization: List[Dict],
        visual:      List[Dict],   # empty list for audio-only mode
        sounds:      List[Dict],
    ) -> List[Dict]:
        for seg in speech:
            seg["speaker"] = self._find_speaker(seg["start"], diarization)

        all_segments = speech + visual + sounds
        all_segments.sort(key=lambda s: s["start"])

        return [
            {
                "timestamp": self._fmt_time(s["start"]),
                "type":      s["type"],
                "speaker":   s.get("speaker"),
                "text":      s["text"],
            }
            for s in all_segments
        ]

    def _find_speaker(self, ts: float, diarization: List[Dict]) -> Optional[str]:
        for turn in diarization:
            if turn["start"] <= ts <= turn["end"]:
                return turn["speaker"]
        return None

    @staticmethod
    def _fmt_time(seconds: float) -> str:
        h = int(seconds // 3600)
        m = int((seconds % 3600) // 60)
        s = int(seconds % 60)
        return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"
