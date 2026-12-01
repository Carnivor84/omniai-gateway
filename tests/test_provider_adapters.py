"""Offline contract tests for native-provider payload adapters."""
import base64
import pytest
import provider_adapters as adapters


def test_gemini_text_request_and_generation_options():
    result = adapters.gemini_request({
        "model": "gemini-test",
        "messages": [
            {"role": "system", "content": "Be concise"},
            {"role": "user", "content": "Hello"},
        ],
        "temperature": 0.3,
        "max_tokens": 128,
    })
    assert result["systemInstruction"] == {"parts": [{"text": "Be concise"}]}
    assert result["contents"] == [{"role": "user", "parts": [{"text": "Hello"}]}]
    assert result["generationConfig"] == {"temperature": 0.3, "maxOutputTokens": 128}


def test_gemini_rejects_remote_media():
    with pytest.raises(ValueError, match="Only inline media"):
        adapters.gemini_request({
            "model": "gemini-test",
            "messages": [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": "https://example.com/image.png"}}
            ]}],
        })


def test_gemini_inline_audio():
    encoded = base64.b64encode(b"audio-bytes").decode()
    result = adapters.gemini_request({
        "model": "gemini-test",
        "messages": [{"role": "user", "content": [
            {"type": "input_audio", "input_audio": {"format": "wav", "data": encoded}}
        ]}],
    })
    assert result["contents"][0]["parts"][0]["inlineData"] == {
        "mimeType": "audio/wav", "data": encoded
    }


def test_bedrock_converse_text_payload():
    result = adapters.bedrock_request({
        "model": "bedrock-test",
        "messages": [{"role": "user", "content": "Hello"}],
        "max_tokens": 100,
    })
    assert result["messages"] == [{"role": "user", "content": [{"text": "Hello"}]}]
    assert result["inferenceConfig"] == {"maxTokens": 100}


def test_bedrock_streaming_is_explicitly_unsupported():
    with pytest.raises(ValueError, match="streaming not supported"):
        adapters.bedrock_request({
            "model": "bedrock-test",
            "messages": [{"role": "user", "content": "Hello"}],
            "stream": True,
        })
