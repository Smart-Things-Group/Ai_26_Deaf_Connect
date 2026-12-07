"""NOVA TTS for committed Vietnamese text. No request logs contain the text."""
import http.client
import json
from pathlib import Path

HOST = "api.openai.com"
PATH = "/v1/audio/speech"
MODEL = "gpt-4o-mini-tts"
VOICE = "nova"
MAX_TEXT = 500
MAX_AUDIO_BYTES = 5_000_000


def load_settings(path):
    """Require both a server-side key and explicit approval for sending text."""
    path = Path(path)
    if not path.is_file():
        return None
    values = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        name, separator, value = line.partition("=")
        if separator and not name.strip().startswith("#"):
            values[name.strip()] = value.strip().strip("\"'")
    if values.get("NOVA_TTS_DATA_PROCESSING_APPROVED", "").lower() != "true":
        return None
    return values.get("OPENAI_API_KEY") or None


def synthesize(text, api_key):
    text = text.strip()
    if not 0 < len(text) <= MAX_TEXT:
        raise ValueError("invalid_text")
    body = json.dumps({
        "model": MODEL,
        "voice": VOICE,
        "input": text,
        "response_format": "mp3",
        "instructions": "Speak the Vietnamese text clearly and naturally. Do not add words.",
    }, ensure_ascii=False).encode("utf-8")
    connection = http.client.HTTPSConnection(HOST, timeout=20)
    try:
        connection.request("POST", PATH, body, {
            "Content-Type": "application/json",
            "Authorization": "Bearer " + api_key,
        })
        response = connection.getresponse()
        data = response.read(MAX_AUDIO_BYTES + 1)
        if response.status != 200 or len(data) > MAX_AUDIO_BYTES:
            raise RuntimeError("nova_unavailable")
        if len(data) <= 500 or not (data[:3] == b"ID3" or
                                   (data[0] == 0xFF and data[1] & 0xE0 == 0xE0)):
            raise RuntimeError("invalid_nova_audio")
        return data
    finally:
        connection.close()
