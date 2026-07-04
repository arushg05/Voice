import os
import json
import re
import warnings
from pathlib import Path

# Suppress some whisper warnings
warnings.filterwarnings("ignore", category=UserWarning, module="whisper")


class STTService:
    def __init__(self, model_name: str | None = None, use_mock: bool = False):
        self.use_mock = use_mock
        self.model_name = model_name or os.environ.get("WHISPER_MODEL", "large-v3")
        # Lazy-loaded on first transcribe so importing the API doesn't block
        # for minutes downloading/loading the ~3GB whisper model.
        self._model = None

        # Load phonetic map
        map_path = Path(__file__).parent / "phonetic_map.json"
        if map_path.exists():
            with open(map_path, "r") as f:
                self.phonetic_map = json.load(f)
        else:
            self.phonetic_map = {}

    @property
    def model(self):
        if self._model is None:
            import whisper
            self._model = whisper.load_model(self.model_name)
        return self._model

    def transcribe(self, audio_path: str | Path) -> str:
        """Transcribe an audio file and apply phonetic corrections."""
        if self.use_mock:
            # Simple mock for testing without loading massive whisper model
            return self._apply_corrections("buy 100 shares of SPY at market")

        result = self.model.transcribe(str(audio_path))
        text = result.get("text", "")
        return self._apply_corrections(text)

    def _apply_corrections(self, text: str) -> str:
        """Apply a simple whole-word replacement based on the phonetic map."""
        corrected_text = text.lower()
        for wrong, right in self.phonetic_map.items():
            pattern = re.compile(rf"\b{re.escape(wrong)}\b", re.IGNORECASE)
            corrected_text = pattern.sub(right, corrected_text)

        return corrected_text
