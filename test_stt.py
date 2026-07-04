import sys
from vocaltrade.stt_service import STTService

def main():
    if len(sys.argv) < 2:
        print("Usage: python test_stt.py <path_to_audio_file>")
        sys.exit(1)

    audio_path = sys.argv[1]
    
    print(f"Loading Whisper model (using 'base' for faster testing)...")
    # Using 'base' model to avoid downloading the massive 3GB 'large-v3' for a quick test
    stt = STTService(model_name="base", use_mock=False)
    
    print(f"Transcribing {audio_path}...")
    transcript = stt.transcribe(audio_path)
    
    print("\n--- Transcription Result ---")
    print(transcript)
    print("----------------------------\n")

if __name__ == "__main__":
    main()
