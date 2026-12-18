"""Speaking Coach - Aplicativo local para destravar a fala e audição em inglês."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from src.database import (
    add_chunk,
    delete_chunk,
    end_session,
    get_all_chunks,
    get_dashboard_metrics,
    get_due_chunks,
    increment_session_turn,
    init_db,
    start_session,
    update_chunk_review,
)
from src.llm_coach import (
    evaluate_shadowing,
    generate_roleplay_feedback,
    process_roleplay_turn,
    quick_capture_native_options,
    start_roleplay_conversation,
)
from src.seed_data import seed_initial_chunks
from src.tts_engine import (
    VOICE_OPTIONS,
    clear_roleplay_temp_audio,
    generate_roleplay_audio,
    get_cached_chunk_audio,
    speed_to_rate,
)

ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)

st.set_page_config(
    page_title="Speaking Coach",
    page_icon="🎙️",
    layout="wide",
)

SCENARIOS = [
    "Daily Small Talk (Conversa casual)",
    "Work Alignment (Explicar um projeto ou problema no trabalho)",
    "Unexpected Problem (Resolver um imprevisto ou negociar prazo)",
    "Free Topic (Conversa livre)",
    "Cenário Personalizado",
]

STAGE_LABELS = {
    0: "Novo (1d)",
    1: "Em treino (3d)",
    2: "Firme (7d)",
    3: "Quase lá (15d)",
    4: "Dominado",
}


def init_app_state() -> None:
    """Inicializa banco de dados, seed inicial e variáveis de sessão."""
    if "db_initialized" not in st.session_state:
        init_db()
        seed_initial_chunks()
        st.session_state["db_initialized"] = True

    defaults = {
        "last_shadowing_hash": None,
        "shadowing_feedback": None,
        "shadowing_chunk_id": None,
        "shadowing_audio_bytes": None,
        "shadowing_audio_autoplay": False,
        "rp_active": False,
        "rp_session_id": None,
        "rp_scenario": SCENARIOS[0],
        "rp_custom_context": "",
        "rp_history": [],
        "rp_last_audio_hash": None,
        "rp_input_counter": 0,
        "rp_autoplay_index": -1,
        "rp_revealed_turns": set(),
        "rp_feedback": None,
        "rp_saved_improvements": set(),
        "capture_last_audio_hash": None,
        "capture_result": None,
        "capture_audio_preview": {},
        "bank_audio_preview": {},
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _clean_key(raw: str) -> str:
    val = raw.strip()
    if val.startswith("GEMINI_API_KEY="):
        val = val.split("=", 1)[1].strip()
    return val.strip('"').strip("'").strip()


def get_api_key() -> str:
    """Obtém a GEMINI_API_KEY do .env ou da sidebar temporária."""
    env_key = _clean_key(os.getenv("GEMINI_API_KEY", ""))
    sidebar_key = _clean_key(st.session_state.get("temp_gemini_api_key", ""))
    return sidebar_key or env_key


def render_sidebar() -> tuple[str, str]:
    """Renderiza a barra lateral com status da API e preferências de voz."""
    with st.sidebar:
        st.title("🎙️ Speaking Coach")
        st.caption("Destrave sua fala e audição em inglês com chunks reais — zero gramática.")

        st.divider()
        st.subheader("🔑 Configuração da IA")
        env_key = _clean_key(os.getenv("GEMINI_API_KEY", ""))
        sidebar_key = _clean_key(st.session_state.get("temp_gemini_api_key", ""))
        if sidebar_key:
            st.success("Usando chave informada na barra lateral")
        elif env_key:
            st.success("GEMINI_API_KEY carregada do ambiente/.env")
        else:
            st.warning("GEMINI_API_KEY não encontrada no .env")

        with st.expander("Informar / trocar chave manualmente", expanded=not (env_key or sidebar_key)):
            st.text_input(
                "Chave da API do Gemini (AIza...):",
                type="password",
                key="temp_gemini_api_key",
                help="Obtenha gratuitamente em https://aistudio.google.com/apikey",
            )

        st.divider()
        st.subheader("🗣️ Preferência de Voz")
        voice_label = st.selectbox(
            "Voz do Coach",
            options=list(VOICE_OPTIONS.keys()),
            index=0,
        )
        selected_voice = VOICE_OPTIONS[voice_label]

        st.divider()
        metrics = get_dashboard_metrics()
        st.metric("🔥 Dias seguidos (streak)", f"{metrics['streak_days']}d")
        st.metric("🏆 Chunks dominados", metrics["mastered_chunks"])
        st.metric("✅ Sessões concluídas", metrics["completed_sessions"])

    return get_api_key(), selected_voice


def render_api_missing_banner() -> None:
    """Exibe instrução amigável quando a chave do Gemini não está configurada."""
    st.warning(
        "**Chave do Gemini não configurada.** "
        "Para usar a avaliação por voz, o roleplay e a captura rápida, "
        "copie `.env.example` para `.env` e preencha `GEMINI_API_KEY=...`, "
        "ou cole sua chave temporariamente na barra lateral esquerda."
    )


def render_module_1_shadowing(api_key: str, selected_voice: str) -> None:
    """Módulo 1: Aquecimento & Shadowing (Chunks)."""
    st.header("🔥 Aquecimento & Shadowing")
    st.caption("Ouça o bloco pronto, repita em voz alta e ajuste o ritmo com repetição espaçada.")

    due_chunks = get_due_chunks()
    if not due_chunks:
        st.success("Você zerou os chunks agendados para hoje! Que tal partir para o Roleplay por Voz?")
        return

    chunk = due_chunks[0]
    if st.session_state["shadowing_chunk_id"] != chunk["id"]:
        st.session_state["shadowing_chunk_id"] = chunk["id"]
        st.session_state["shadowing_feedback"] = None
        st.session_state["shadowing_audio_bytes"] = None
        st.session_state["last_shadowing_hash"] = None

    st.info(f"Chunks pendentes hoje: **{len(due_chunks)}**")

    with st.container(border=True):
        st.markdown(f"### {chunk['english_text']}")
        st.markdown(f"**Sentido natural:** {chunk['portuguese_meaning']}")
        st.caption(
            f"Estágio atual: {STAGE_LABELS.get(chunk['stage'], 'Novo')} • "
            f"Categoria: {chunk['category']}"
        )

        col1, col2 = st.columns(2)
        with col1:
            if st.button("🔊 Velocidade Normal (1.0x)", use_container_width=True):
                try:
                    audio_bytes = get_cached_chunk_audio(
                        chunk["english_text"], voice=selected_voice, rate="+0%"
                    )
                    st.session_state["shadowing_audio_bytes"] = audio_bytes
                    st.session_state["shadowing_audio_autoplay"] = True
                except Exception as exc:
                    st.error(f"Erro ao gerar áudio: {exc}")

        with col2:
            if st.button("🐢 Velocidade Shadowing (0.8x)", use_container_width=True):
                try:
                    audio_bytes = get_cached_chunk_audio(
                        chunk["english_text"], voice=selected_voice, rate="-20%"
                    )
                    st.session_state["shadowing_audio_bytes"] = audio_bytes
                    st.session_state["shadowing_audio_autoplay"] = True
                except Exception as exc:
                    st.error(f"Erro ao gerar áudio: {exc}")

        if st.session_state["shadowing_audio_bytes"]:
            st.audio(
                st.session_state["shadowing_audio_bytes"],
                format="audio/mp3",
                autoplay=st.session_state["shadowing_audio_autoplay"],
            )
            st.session_state["shadowing_audio_autoplay"] = False

    st.subheader("🎤 Sua vez: repita em voz alta")
    recorded_audio = st.audio_input(
        "Repita a frase em voz alta",
        key=f"shadowing_input_{chunk['id']}",
    )

    if recorded_audio is not None:
        audio_bytes = recorded_audio.getvalue()
        audio_hash = hashlib.sha256(audio_bytes).hexdigest()

        if audio_hash != st.session_state["last_shadowing_hash"]:
            st.session_state["last_shadowing_hash"] = audio_hash
            if not api_key:
                render_api_missing_banner()
            else:
                with st.spinner("Ouvindo sua pronúncia e ritmo..."):
                    try:
                        feedback = evaluate_shadowing(
                            api_key=api_key,
                            target_phrase=chunk["english_text"],
                            audio_bytes=audio_bytes,
                        )
                        st.session_state["shadowing_feedback"] = feedback
                    except Exception as exc:
                        st.error(f"Não foi possível avaliar o áudio agora: {exc}")

    feedback = st.session_state.get("shadowing_feedback")
    if feedback is not None:
        with st.container(border=True):
            st.markdown(f"**O que eu ouvi:** _{feedback.transcript}_")
            st.success(f"**Ficou claro:** {feedback.clear_points}")
            st.info(f"**Dica prática:** {feedback.pronunciation_tip}")

    st.markdown("#### Como foi para você?")
    b1, b2, b3 = st.columns(3)
    with b1:
        if st.button("✅ Fácil", use_container_width=True, key=f"easy_{chunk['id']}"):
            res = update_chunk_review(chunk["id"], "easy")
            st.toast(f"Agendado para daqui a {res['days']} dia(s)!")
            st.session_state["shadowing_feedback"] = None
            st.rerun()
    with b2:
        if st.button("🟡 Médio", use_container_width=True, key=f"medium_{chunk['id']}"):
            res = update_chunk_review(chunk["id"], "medium")
            st.toast(f"Agendado para daqui a {res['days']} dia(s)!")
            st.session_state["shadowing_feedback"] = None
            st.rerun()
    with b3:
        if st.button("🔁 Travou", use_container_width=True, key=f"hard_{chunk['id']}"):
            res = update_chunk_review(chunk["id"], "hard")
            st.toast(f"Vamos revisar amanhã ({res['days']} dia)!")
            st.session_state["shadowing_feedback"] = None
            st.rerun()


def render_module_2_roleplay(api_key: str, selected_voice: str) -> None:
    """Módulo 2: Roleplay por Voz (Conversação Real)."""
    st.header("🎙️ Roleplay por Voz")
    st.caption("Treine audição e resposta rápida em situações reais. Respostas curtas para você falar mais.")

    col_cfg1, col_cfg2, col_cfg3 = st.columns([2, 1, 1])
    with col_cfg1:
        scenario = st.selectbox("Cenário da conversa", SCENARIOS, key="rp_scenario_select")
    with col_cfg2:
        rp_speed = st.select_slider(
            "Velocidade do bot",
            options=[0.85, 1.0, 1.1],
            value=1.0,
            format_func=lambda x: f"{x:.2f}x",
        )
    with col_cfg3:
        audio_only = st.toggle(
            "Modo Só Áudio (Ocultar texto do bot)",
            value=True,
            help="Desative apenas se quiser ler todas as falas do bot automaticamente.",
        )

    custom_context = ""
    if scenario == "Cenário Personalizado":
        custom_context = st.text_input(
            "Descreva a situação em poucas palavras:",
            placeholder="Ex: Explicar para meu gerente americano que o servidor caiu e precisamos de 2 horas.",
        )

    col_btn1, col_btn2 = st.columns(2)
    with col_btn1:
        if st.button("▶️ Iniciar Conversa", type="primary", use_container_width=True):
            if not api_key:
                render_api_missing_banner()
            else:
                clear_roleplay_temp_audio()
                with st.spinner("Preparando o interlocutor..."):
                    try:
                        start_resp = start_roleplay_conversation(
                            api_key=api_key,
                            scenario=scenario,
                            custom_context=custom_context,
                        )
                        session_id = start_session(scenario)
                        rate_str = speed_to_rate(rp_speed)
                        audio_bytes = generate_roleplay_audio(
                            text=start_resp.bot_reply,
                            turn_id="turn_0",
                            voice=selected_voice,
                            rate=rate_str,
                        )
                        st.session_state["rp_active"] = True
                        st.session_state["rp_session_id"] = session_id
                        st.session_state["rp_scenario"] = scenario
                        st.session_state["rp_custom_context"] = custom_context
                        st.session_state["rp_history"] = [
                            {
                                "role": "assistant",
                                "text": start_resp.bot_reply,
                                "audio_bytes": audio_bytes,
                            }
                        ]
                        st.session_state["rp_autoplay_index"] = 0
                        st.session_state["rp_revealed_turns"] = set()
                        st.session_state["rp_feedback"] = None
                        st.session_state["rp_saved_improvements"] = set()
                        st.session_state["rp_last_audio_hash"] = None
                        st.session_state["rp_input_counter"] += 1
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Erro ao iniciar roleplay: {exc}")

    with col_btn2:
        can_finish = st.session_state["rp_active"] and len(st.session_state["rp_history"]) >= 2
        if st.button(
            "🏁 Encerrar Sessão e Ver Feedback",
            disabled=not can_finish,
            use_container_width=True,
        ):
            if not api_key:
                render_api_missing_banner()
            else:
                with st.spinner("Analisando sua naturalidade na conversa..."):
                    try:
                        if st.session_state["rp_session_id"] is not None:
                            end_session(st.session_state["rp_session_id"])
                        feedback = generate_roleplay_feedback(
                            api_key=api_key,
                            scenario=st.session_state["rp_scenario"],
                            history=st.session_state["rp_history"],
                        )
                        st.session_state["rp_feedback"] = feedback
                        st.session_state["rp_active"] = False
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Erro ao gerar feedback: {exc}")

    # Exibição do histórico da conversa
    history = st.session_state["rp_history"]
    if history:
        st.divider()
        for idx, msg in enumerate(history):
            if msg["role"] == "assistant":
                with st.chat_message("assistant"):
                    should_autoplay = idx == st.session_state["rp_autoplay_index"]
                    st.audio(
                        msg["audio_bytes"],
                        format="audio/mp3",
                        autoplay=should_autoplay,
                    )
                    if should_autoplay:
                        st.session_state["rp_autoplay_index"] = -1

                    is_revealed = idx in st.session_state["rp_revealed_turns"]
                    if not audio_only or is_revealed:
                        st.markdown(msg["text"])
                    else:
                        if st.button("👁️ Mostrar transcrição", key=f"reveal_{idx}"):
                            st.session_state["rp_revealed_turns"].add(idx)
                            st.rerun()
            else:
                with st.chat_message("user"):
                    st.markdown(msg["text"])

    # Entrada de voz do usuário durante roleplay ativo
    if st.session_state["rp_active"]:
        st.divider()
        user_audio = st.audio_input(
            "Responda falando em inglês",
            key=f"rp_audio_{st.session_state['rp_input_counter']}",
        )
        if user_audio is not None:
            audio_bytes = user_audio.getvalue()
            audio_hash = hashlib.sha256(audio_bytes).hexdigest()

            if audio_hash != st.session_state["rp_last_audio_hash"]:
                st.session_state["rp_last_audio_hash"] = audio_hash
                if not api_key:
                    render_api_missing_banner()
                else:
                    with st.spinner("Ouvindo e preparando resposta..."):
                        try:
                            turn_resp = process_roleplay_turn(
                                api_key=api_key,
                                scenario=st.session_state["rp_scenario"],
                                custom_context=st.session_state["rp_custom_context"],
                                history=st.session_state["rp_history"],
                                audio_bytes=audio_bytes,
                            )
                            rate_str = speed_to_rate(rp_speed)
                            bot_audio = generate_roleplay_audio(
                                text=turn_resp.bot_reply,
                                turn_id=f"turn_{len(history) + 1}",
                                voice=selected_voice,
                                rate=rate_str,
                            )
                            st.session_state["rp_history"].append(
                                {"role": "user", "text": turn_resp.user_transcript}
                            )
                            st.session_state["rp_history"].append(
                                {
                                    "role": "assistant",
                                    "text": turn_resp.bot_reply,
                                    "audio_bytes": bot_audio,
                                }
                            )
                            if st.session_state["rp_session_id"] is not None:
                                increment_session_turn(st.session_state["rp_session_id"])

                            st.session_state["rp_autoplay_index"] = len(st.session_state["rp_history"]) - 1
                            st.session_state["rp_input_counter"] += 1
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Erro ao processar sua fala: {exc}")

    # Feedback final
    rp_feedback = st.session_state.get("rp_feedback")
    if rp_feedback is not None:
        st.divider()
        st.subheader("✨ Feedback Natural da Sessão")
        st.info(rp_feedback.overall_comment_pt)

        if not rp_feedback.improvements:
            st.success("Suas falas soaram super naturais nessa conversa!")
        else:
            for idx, item in enumerate(rp_feedback.improvements):
                with st.container(border=True):
                    st.markdown(f"**Você disse:** {item.what_you_said}")
                    st.markdown(f"**Um nativo diria:** `{item.native_version}`")
                    st.caption(f"Sentido natural: {item.meaning_pt}")

                    already_saved = idx in st.session_state["rp_saved_improvements"]
                    if st.button(
                        "💾 Salvar no meu banco de Chunks" if not already_saved else "✅ Salvo para amanhã",
                        key=f"save_imp_{idx}",
                        disabled=already_saved,
                    ):
                        ok, msg = add_chunk(
                            english_text=item.native_version,
                            portuguese_meaning=item.meaning_pt,
                            category="feedback",
                            days_until_review=1,
                        )
                        st.session_state["rp_saved_improvements"].add(idx)
                        st.toast(msg)
                        st.rerun()


def render_module_3_bank(api_key: str, selected_voice: str) -> None:
    """Módulo 3: Meu Banco de Chunks & Captura Rápida."""
    st.header("📚 Meu Banco de Chunks & Captura Rápida")

    metrics = get_dashboard_metrics()
    m1, m2, m3 = st.columns(3)
    m1.metric("Sessões concluídas", metrics["completed_sessions"])
    m2.metric("Chunks dominados", metrics["mastered_chunks"])
    m3.metric("Dias seguidos (streak)", f"{metrics['streak_days']} dia(s)")

    st.divider()
    st.subheader("💡 Como um nativo diria isso?")
    st.caption("Digite ou fale uma frase em português que você sentiu falta no dia a dia.")

    c1, c2 = st.columns([2, 1])
    with c1:
        pt_phrase = st.text_input(
            "Frase em português:",
            placeholder="Ex: Deixa eu dar uma olhada nisso e já te retorno.",
        )
        if st.button("🔎 Ver opções naturais", type="primary"):
            if not api_key:
                render_api_missing_banner()
            elif not pt_phrase.strip():
                st.warning("Digite uma frase em português primeiro.")
            else:
                with st.spinner("Buscando expressões naturais..."):
                    try:
                        st.session_state["capture_result"] = quick_capture_native_options(
                            api_key=api_key,
                            portuguese_text=pt_phrase,
                        )
                        st.session_state["capture_source_pt"] = pt_phrase.strip()
                    except Exception as exc:
                        st.error(f"Erro ao consultar Gemini: {exc}")

    with c2:
        capture_audio = st.audio_input("Ou fale em português", key="capture_audio_input")
        if capture_audio is not None:
            audio_bytes = capture_audio.getvalue()
            audio_hash = hashlib.sha256(audio_bytes).hexdigest()
            if audio_hash != st.session_state["capture_last_audio_hash"]:
                st.session_state["capture_last_audio_hash"] = audio_hash
                if not api_key:
                    render_api_missing_banner()
                else:
                    with st.spinner("Ouvindo e traduzindo naturalmente..."):
                        try:
                            st.session_state["capture_result"] = quick_capture_native_options(
                                api_key=api_key,
                                audio_bytes=audio_bytes,
                            )
                            st.session_state["capture_source_pt"] = "Expressão capturada por voz"
                        except Exception as exc:
                            st.error(f"Erro ao processar áudio: {exc}")

    capture_res = st.session_state.get("capture_result")
    if capture_res is not None:
        col_opt1, col_opt2 = st.columns(2)
        options = [
            ("casual", "😎 Opção Casual", capture_res.casual_option, capture_res.casual_context_pt),
            ("work", "💼 Opção Profissional", capture_res.professional_option, capture_res.professional_context_pt),
        ]
        for col, (cat, title, eng_text, note_pt) in zip([col_opt1, col_opt2], options):
            with col:
                with st.container(border=True):
                    st.markdown(f"**{title}**")
                    st.markdown(f"#### {eng_text}")
                    st.caption(note_pt)
                    b_listen, b_save = st.columns(2)
                    with b_listen:
                        if st.button("🔊 Ouvir", key=f"listen_cap_{cat}", use_container_width=True):
                            st.session_state["capture_audio_preview"][cat] = get_cached_chunk_audio(
                                eng_text, voice=selected_voice, rate="+0%"
                            )
                    with b_save:
                        if st.button("💾 Salvar", key=f"save_cap_{cat}", use_container_width=True):
                            meaning = st.session_state.get("capture_source_pt", note_pt)
                            ok, msg = add_chunk(
                                english_text=eng_text,
                                portuguese_meaning=meaning,
                                category=cat,
                                days_until_review=0,
                            )
                            st.toast(msg)
                            st.rerun()

                    if cat in st.session_state["capture_audio_preview"]:
                        st.audio(
                            st.session_state["capture_audio_preview"][cat],
                            format="audio/mp3",
                            autoplay=True,
                        )
                        del st.session_state["capture_audio_preview"][cat]

    st.divider()
    st.subheader("🗂️ Todos os Chunks Cadastrados")
    chunks = get_all_chunks()
    if not chunks:
        st.info("Nenhum chunk cadastrado ainda.")
        return

    for item in chunks:
        c_text, c_meta, c_listen, c_del = st.columns([4, 2, 1, 1])
        with c_text:
            st.markdown(f"**{item['english_text']}**")
            st.caption(item["portuguese_meaning"])
        with c_meta:
            st.text(f"Estágio: {STAGE_LABELS.get(item['stage'], 'Novo')}")
            st.caption(f"Próxima: {item['next_review_date']}")
        with c_listen:
            if st.button("🔊", key=f"bank_listen_{item['id']}", help="Ouvir chunk"):
                st.session_state["bank_audio_preview"][item["id"]] = get_cached_chunk_audio(
                    item["english_text"], voice=selected_voice, rate="+0%"
                )
        with c_del:
            if st.button("🗑️", key=f"bank_del_{item['id']}", help="Excluir chunk"):
                delete_chunk(item["id"])
                st.toast("Chunk removido.")
                st.rerun()

        if item["id"] in st.session_state["bank_audio_preview"]:
            st.audio(
                st.session_state["bank_audio_preview"][item["id"]],
                format="audio/mp3",
                autoplay=True,
            )
            del st.session_state["bank_audio_preview"][item["id"]]


def main() -> None:
    init_app_state()
    api_key, selected_voice = render_sidebar()

    if not api_key:
        render_api_missing_banner()

    tab1, tab2, tab3 = st.tabs(
        [
            "🔥 1. Aquecimento & Shadowing",
            "🎙️ 2. Roleplay por Voz",
            "📚 3. Banco de Chunks & Captura",
        ]
    )

    with tab1:
        render_module_1_shadowing(api_key, selected_voice)
    with tab2:
        render_module_2_roleplay(api_key, selected_voice)
    with tab3:
        render_module_3_bank(api_key, selected_voice)


if __name__ == "__main__":
    main()
