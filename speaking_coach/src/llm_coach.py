"""Camada de IA multimodal (áudio + texto) usando google-genai (gemini-2.5-flash)."""

from __future__ import annotations

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

MODEL_NAME = "gemini-2.5-flash"

SYSTEM_PEDAGOGICAL_RULES = """
Você é o Speaking Coach, um treinador prático de fala e audição em inglês para brasileiros.
Regras obrigatórias:
1. ZERO GRAMÁTICA: Nunca use termos como "present perfect", "phrasal verb", "auxiliary verb", "conditional", "simple past", "gerund", "modal verb" ou qualquer jargão gramatical.
2. FOCO EM CHUNKS: Ensine blocos prontos de linguagem natural e real.
3. RITMO DE CONVERSA: No roleplay, responda com no máximo 2 a 3 frases curtas e naturais em inglês.
4. FEEDBACK NATURAL: Quando corrigir, use sempre equivalências naturais de nativos sem explicar regras gramaticais.
"""


class ShadowingFeedback(BaseModel):
    transcript: str = Field(description="O que o usuário falou em inglês.")
    clear_points: str = Field(
        description="Em português, breve elogio sobre o que ficou claro e natural."
    )
    pronunciation_tip: str = Field(
        description=(
            "Em português, diga se alguma palavra foi engolida ou soou travada com uma dica "
            "fonética simples (ex: 'soa como...', sem símbolos fonéticos IPA). Se ficou ótimo, dê um reforço positivo."
        )
    )


class RoleplayStartResponse(BaseModel):
    bot_reply: str = Field(
        description="Fala inicial curta (1 a 2 frases curtas) e natural em inglês para abrir o diálogo."
    )


class RoleplayTurnResponse(BaseModel):
    user_transcript: str = Field(
        description="Transcrição fiel do que o usuário disse em inglês no áudio."
    )
    bot_reply: str = Field(
        description="Resposta curta e natural do personagem em inglês (máximo 2 a 3 frases curtas)."
    )


class NaturalnessImprovement(BaseModel):
    what_you_said: str = Field(description="Frase original dita pelo usuário.")
    native_version: str = Field(description="Como um nativo falaria naturalmente.")
    meaning_pt: str = Field(description="Sentido natural em português (não tradução literal).")


class RoleplayFeedbackResponse(BaseModel):
    overall_comment_pt: str = Field(
        description="Comentário breve e encorajador em português sobre a conversa, sem termos gramaticais."
    )
    improvements: list[NaturalnessImprovement] = Field(
        default_factory=list,
        max_length=3,
        description="Até 3 melhorias práticas de naturalidade no formato Você disse -> Um nativo diria.",
    )


class QuickCaptureResponse(BaseModel):
    casual_option: str = Field(description="Opção natural em inglês para contexto casual.")
    casual_context_pt: str = Field(
        description="Explicação curta em português de quando usar a opção casual, sem termos gramaticais."
    )
    professional_option: str = Field(
        description="Opção natural em inglês para contexto profissional."
    )
    professional_context_pt: str = Field(
        description="Explicação curta em português de quando usar a opção profissional, sem termos gramaticais."
    )


def _get_client(api_key: str) -> genai.Client:
    return genai.Client(api_key=api_key)


def evaluate_shadowing(
    api_key: str,
    target_phrase: str,
    audio_bytes: bytes,
    mime_type: str = "audio/wav",
) -> ShadowingFeedback:
    """Avalia a repetição em voz alta do usuário comparando com a frase-alvo."""
    client = _get_client(api_key)
    prompt = (
        f"O usuário está treinando shadowing da seguinte frase em inglês:\n"
        f'Frase-alvo: "{target_phrase}"\n\n'
        "Ouça o áudio enviado e avalie em português de forma breve, prática e encorajadora:\n"
        "- Transcreva o que você ouviu.\n"
        "- Destaque o que ficou claro e natural.\n"
        "- Diga se alguma palavra foi engolida ou soou travada, dando uma dica fonética simples "
        "(ex: 'junte o som de...', sem usar símbolos IPA ou termos gramaticais)."
    )

    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=[
            types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
            prompt,
        ],
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PEDAGOGICAL_RULES,
            response_mime_type="application/json",
            response_schema=ShadowingFeedback,
            temperature=0.4,
        ),
    )
    return ShadowingFeedback.model_validate_json(response.text)


def start_roleplay_conversation(
    api_key: str,
    scenario: str,
    custom_context: str = "",
) -> RoleplayStartResponse:
    """Gera a primeira fala do bot para iniciar o roleplay."""
    client = _get_client(api_key)
    scenario_desc = scenario
    if custom_context.strip():
        scenario_desc = f"{scenario} - Contexto do usuário: {custom_context.strip()}"

    prompt = (
        f"Cenário do roleplay: {scenario_desc}\n\n"
        "Inicie a conversa interpretando o interlocutor em inglês. "
        "Fale de forma natural, amigável e curta (1 a 2 frases curtas), "
        "deixando espaço claro para o usuário responder."
    )

    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PEDAGOGICAL_RULES,
            response_mime_type="application/json",
            response_schema=RoleplayStartResponse,
            temperature=0.7,
        ),
    )
    return RoleplayStartResponse.model_validate_json(response.text)


def process_roleplay_turn(
    api_key: str,
    scenario: str,
    custom_context: str,
    history: list[dict[str, str]],
    audio_bytes: bytes,
    mime_type: str = "audio/wav",
) -> RoleplayTurnResponse:
    """Transcreve a fala do usuário e gera a resposta curta do bot em uma única chamada."""
    client = _get_client(api_key)
    scenario_desc = scenario
    if custom_context.strip():
        scenario_desc = f"{scenario} - Contexto: {custom_context.strip()}"

    history_lines = []
    for msg in history[-10:]:
        speaker = "Bot" if msg["role"] == "assistant" else "Usuário"
        history_lines.append(f"{speaker}: {msg['text']}")
    history_block = "\n".join(history_lines) if history_lines else "(Início da conversa)"

    prompt = (
        f"Cenário: {scenario_desc}\n\n"
        f"Histórico recente da conversa:\n{history_block}\n\n"
        "Ouça o áudio mais recente do usuário:\n"
        "1. Transcreva fielmente o que o usuário disse em inglês (user_transcript).\n"
        "2. Responda no personagem mantendo o ritmo dinâmico: no máximo 2 a 3 frases curtas e naturais em inglês (bot_reply), "
        "incentivando o usuário a continuar falando."
    )

    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=[
            types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
            prompt,
        ],
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PEDAGOGICAL_RULES,
            response_mime_type="application/json",
            response_schema=RoleplayTurnResponse,
            temperature=0.6,
        ),
    )
    return RoleplayTurnResponse.model_validate_json(response.text)


def generate_roleplay_feedback(
    api_key: str,
    scenario: str,
    history: list[dict[str, str]],
) -> RoleplayFeedbackResponse:
    """Analisa toda a conversa ao final e retorna até 3 melhorias de naturalidade."""
    client = _get_client(api_key)
    transcript_text = "\n".join(
        f"{'Bot' if m['role'] == 'assistant' else 'Usuário'}: {m['text']}"
        for m in history
    )

    prompt = (
        f"Cenário praticado: {scenario}\n\n"
        f"Transcrição completa da conversa:\n{transcript_text}\n\n"
        "Analise apenas as falas do Usuário e retorne:\n"
        "- Um comentário geral breve e encorajador em português.\n"
        "- Até 3 melhorias de naturalidade no formato 'what_you_said' -> 'native_version', "
        "junto com o 'meaning_pt' (sentido natural em português).\n"
        "Se o usuário falou bem, ainda assim sugira formas mais idiomáticas/naturais que um nativo usaria. "
        "NUNCA use termos gramaticais."
    )

    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PEDAGOGICAL_RULES,
            response_mime_type="application/json",
            response_schema=RoleplayFeedbackResponse,
            temperature=0.4,
        ),
    )
    return RoleplayFeedbackResponse.model_validate_json(response.text)


def quick_capture_native_options(
    api_key: str,
    portuguese_text: str | None = None,
    audio_bytes: bytes | None = None,
    mime_type: str = "audio/wav",
) -> QuickCaptureResponse:
    """Recebe uma frase em português (texto ou áudio) e retorna 2 opções naturais em inglês."""
    client = _get_client(api_key)

    if audio_bytes is not None:
        contents: list[types.Part | str] = [
            types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
            (
                "Ouça o que o usuário disse em português e responda com 2 formas naturais de dizer isso em inglês: "
                "uma opção casual e uma opção profissional, cada uma com uma nota breve de uso em português (sem termos gramaticais)."
            ),
        ]
    else:
        contents = [
            (
                f'O usuário quer saber como um nativo diria isso em inglês: "{portuguese_text}"\n\n'
                "Retorne 2 opções naturais em inglês: uma casual e uma profissional, "
                "cada uma com uma breve nota de uso em português (sem termos gramaticais)."
            )
        ]

    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PEDAGOGICAL_RULES,
            response_mime_type="application/json",
            response_schema=QuickCaptureResponse,
            temperature=0.5,
        ),
    )
    return QuickCaptureResponse.model_validate_json(response.text)
