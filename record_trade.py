import os
import requests
import sys
import queue

try:
    import sounddevice as sd
    import numpy as np
    import scipy.io.wavfile as wav
except ImportError:
    print("Please install required packages first:")
    print("pip install sounddevice scipy requests numpy")
    sys.exit(1)

API_PORT = int(os.getenv("VOCALTRADE_API_PORT", "8000"))
API_URL = f"http://127.0.0.1:{API_PORT}/api/v1/order/audio"
DURATION = 5  # seconds
SAMPLE_RATE = 44100
FILENAME = "test_trade.wav"

def record_audio():
    print(f"\n🎤 Recording... Speak your trade now!")
    print("Example: 'Buy 100 shares of Apple at market'")
    print(">>> Press ENTER to stop recording <<<")
    
    q = queue.Queue()
    
    def callback(indata, frames, time, status):
        q.put(indata.copy())
        
    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype='int16', callback=callback):
        input()  # Wait for Enter
        
    print("Stopping recording...")
    
    audio_data = []
    while not q.empty():
        audio_data.append(q.get())
        
    audio_data = np.concatenate(audio_data, axis=0)
    
    # Save as WAV file
    wav.write(FILENAME, SAMPLE_RATE, audio_data)
    print(f"✅ Audio saved to {FILENAME}")

def send_audio():
    print("🚀 Sending to VocalTrade API...")
    try:
        with open(FILENAME, 'rb') as f:
            files = {'file': (FILENAME, f, 'audio/wav')}
            response = requests.post(API_URL, files=files)
            
        if response.status_code == 200:
            print("\n✅ Success! Parsed Order:")
            import json
            print(json.dumps(response.json(), indent=2))
        else:
            print(f"\n❌ Error {response.status_code}: {response.text}")
    except requests.exceptions.ConnectionError:
        print(f"\n❌ Failed to connect to {API_URL}. Is the FastAPI server running on port {API_PORT}?")

if __name__ == "__main__":
    record_audio()
    send_audio()
