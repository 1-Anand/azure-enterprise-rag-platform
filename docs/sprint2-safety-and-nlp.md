# Sprint 2: Multi-Modal AI Guardrails, Privacy & Speech Integration

> Integration of Azure AI Content Safety (Prompt Shields), Azure AI Language (PII Redaction & Sentiment Analysis), and Azure AI Speech (Neural TTS & Speech-to-Text).

---

## 🛡️ Architecture & Guardrails Workflow

```mermaid
flowchart TD
    UserAudio[User Voice / Audio Query] -->|Azure AI Speech: STT| Transcribe[Transcribed Query Text]
    UserText[User Text Query] --> Shield[Azure AI Content Safety<br/>Prompt Shields]
    Transcribe --> Shield
    
    Shield -->|Jailbreak / Attack Detected?| Block[Reject Request / 400 Bad Request]
    Shield -->|Safe Query| PII[Azure AI Language<br/>PII Entity Recognition]
    
    PII -->|Masked Text| RAG[Hybrid Search & RAG Generation]
    RAG --> Answer[Grounded RAG Answer]
    Answer -->|Azure AI Speech: Neural TTS| AudioOut[Spoken Audio Response]
```

---

## 🧩 Components Implemented in `src/safety_and_nlp.py`

### 1. Azure AI Content Safety (Prompt Shields)
- **Function:** `screen_prompt_shields(user_prompt: str, documents: list[str])`
- **Purpose:** Detects both **Direct Attacks** (user jailbreak attempts trying to bypass system prompt instructions) and **Indirect Attacks** (adversarial instructions embedded inside third-party uploaded runbook documents).
- **Endpoint:** `/contentsafety/text:shieldPrompt?api-version=2024-09-01`
- **Authentication:** Passwordless Entra ID (`https://cognitiveservices.azure.com/.default`).

### 2. Azure AI Language (PII Redaction & Sentiment Analysis)
- **Function:** `redact_pii_and_analyze_sentiment(text: str)`
- **Purpose:** Automatically identifies and masks personally identifiable information (PII) such as emails, names, phone numbers, and IP addresses before text is indexed or logged, while evaluating customer sentiment.
- **Endpoint:** `/language/:analyze-text?api-version=2023-04-01`
- **Authentication:** Passwordless Entra ID (`https://cognitiveservices.azure.com/.default`).

### 3. Azure AI Speech (Neural TTS & Speech-to-Text)
- **Functions:** 
  - `synthesize_test_wav(text: str)`: Generates high-fidelity 16kHz mono PCM WAV audio using `en-US-JennyNeural`.
  - `transcribe_wav_audio(wav_bytes: bytes)`: Transcribes WAV audio bytes to text via the REST API.
- **Endpoints:** 
  - TTS: `https://{region}.tts.speech.microsoft.com/cognitiveservices/v1`
  - STT: `https://{region}.stt.speech.microsoft.com/speech/recognition/conversation/cognitiveservices/v1`

---

## ⚙️ Environment Variables Required

Add these to your local `.env`:

```env
CONTENT_SAFETY_ENDPOINT=https://<your-content-safety-service>.cognitiveservices.azure.com/
LANGUAGE_ENDPOINT=https://<your-language-service>.cognitiveservices.azure.com/
SPEECH_REGION=eastus
SPEECH_KEY=<your-speech-f0-key>
```
