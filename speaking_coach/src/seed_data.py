"""Chunks práticos iniciais (cotidiano + ambiente profissional) para a 1ª execução."""

from __future__ import annotations

from src.database import add_chunk, is_chunks_empty

INITIAL_CHUNKS: list[dict[str, str]] = [
    # Cotidiano (10 chunks)
    {
        "english_text": "How's it going so far?",
        "portuguese_meaning": "Como estão indo as coisas até agora?",
        "category": "daily",
    },
    {
        "english_text": "I'm just running a bit behind.",
        "portuguese_meaning": "Estou só um pouco atrasado.",
        "category": "daily",
    },
    {
        "english_text": "That makes total sense.",
        "portuguese_meaning": "Faz todo sentido.",
        "category": "daily",
    },
    {
        "english_text": "To be honest, I'm not sure yet.",
        "portuguese_meaning": "Pra ser sincero, ainda não tenho certeza.",
        "category": "daily",
    },
    {
        "english_text": "Let me think about it for a second.",
        "portuguese_meaning": "Deixa eu pensar nisso um segundinho.",
        "category": "daily",
    },
    {
        "english_text": "No worries at all, take your time.",
        "portuguese_meaning": "Sem problemas, pode ir com calma.",
        "category": "daily",
    },
    {
        "english_text": "I'm really looking forward to it.",
        "portuguese_meaning": "Estou bem animado com isso.",
        "category": "daily",
    },
    {
        "english_text": "It slipped my mind completely.",
        "portuguese_meaning": "Me fugiu totalmente da cabeça.",
        "category": "daily",
    },
    {
        "english_text": "Long story short, we had to reschedule.",
        "portuguese_meaning": "Resumindo a história, tivemos que remarcar.",
        "category": "daily",
    },
    {
        "english_text": "Sounds like a plan to me.",
        "portuguese_meaning": "Por mim, fechado.",
        "category": "daily",
    },
    # Ambiente Profissional (10 chunks)
    {
        "english_text": "Just to give you a quick heads-up...",
        "portuguese_meaning": "Só pra te dar um aviso rápido...",
        "category": "work",
    },
    {
        "english_text": "Let's circle back on this tomorrow.",
        "portuguese_meaning": "Vamos retomar esse ponto amanhã.",
        "category": "work",
    },
    {
        "english_text": "We hit a small snag with the timeline.",
        "portuguese_meaning": "Tivemos um pequeno imprevisto com o prazo.",
        "category": "work",
    },
    {
        "english_text": "Could you walk me through how this works?",
        "portuguese_meaning": "Você consegue me explicar passo a passo como isso funciona?",
        "category": "work",
    },
    {
        "english_text": "I'll keep you posted on any updates.",
        "portuguese_meaning": "Vou te mantendo informado sobre qualquer novidade.",
        "category": "work",
    },
    {
        "english_text": "From my perspective, this is the safest route.",
        "portuguese_meaning": "Na minha visão, esse é o caminho mais seguro.",
        "category": "work",
    },
    {
        "english_text": "Let's make sure we're on the same page.",
        "portuguese_meaning": "Vamos garantir que estamos alinhados.",
        "category": "work",
    },
    {
        "english_text": "That's a bit out of scope for now.",
        "portuguese_meaning": "Isso foge um pouco do escopo por enquanto.",
        "category": "work",
    },
    {
        "english_text": "Do you have a minute to sync on this?",
        "portuguese_meaning": "Você tem um minutinho pra alinharmos isso?",
        "category": "work",
    },
    {
        "english_text": "I'll look into it right away.",
        "portuguese_meaning": "Vou dar uma olhada nisso agora mesmo.",
        "category": "work",
    },
]


def seed_initial_chunks() -> int:
    """Popula os 20 chunks iniciais apenas se o banco estiver vazio."""
    if not is_chunks_empty():
        return 0

    inserted = 0
    for item in INITIAL_CHUNKS:
        ok, _ = add_chunk(
            english_text=item["english_text"],
            portuguese_meaning=item["portuguese_meaning"],
            category=item["category"],
            days_until_review=0,
        )
        if ok:
            inserted += 1
    return inserted
