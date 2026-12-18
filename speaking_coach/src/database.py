"""Gerenciamento do banco de dados SQLite, repetição espaçada e métricas do usuário."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "speaking_coach.db"

# Intervalos de repetição espaçada em dias (estágios 0 a 4)
STAGE_INTERVALS = {
    0: 1,
    1: 3,
    2: 7,
    3: 15,
    4: 15,
}


def get_connection() -> sqlite3.Connection:
    """Abre conexão SQLite garantindo a existência da pasta data/."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Cria as tabelas iniciais caso não existam."""
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                english_text TEXT NOT NULL UNIQUE,
                portuguese_meaning TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'general',
                stage INTEGER NOT NULL DEFAULT 0,
                next_review_date TEXT NOT NULL,
                last_reviewed_at TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                scenario TEXT NOT NULL,
                started_at TEXT NOT NULL,
                ended_at TEXT,
                turns_count INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS practice_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                practice_date TEXT NOT NULL UNIQUE,
                activities_count INTEGER NOT NULL DEFAULT 1
            );
            """
        )
        conn.commit()


def is_chunks_empty() -> bool:
    """Verifica se a tabela chunks está vazia (para popular o seed na 1ª execução)."""
    with get_connection() as conn:
        row = conn.execute("SELECT COUNT(*) AS total FROM chunks").fetchone()
        return (row["total"] if row else 0) == 0


def add_chunk(
    english_text: str,
    portuguese_meaning: str,
    category: str = "custom",
    days_until_review: int = 0,
) -> tuple[bool, str]:
    """Adiciona um novo chunk no banco. Retorna (sucesso, mensagem)."""
    clean_en = english_text.strip()
    clean_pt = portuguese_meaning.strip()
    if not clean_en or not clean_pt:
        return False, "Informe a frase em inglês e o sentido em português."

    today = date.today()
    next_review = (today + timedelta(days=days_until_review)).isoformat()
    now_iso = datetime.now().isoformat(timespec="seconds")

    try:
        with get_connection() as conn:
            conn.execute(
                """
                INSERT INTO chunks (
                    english_text, portuguese_meaning, category,
                    stage, next_review_date, created_at
                )
                VALUES (?, ?, ?, 0, ?, ?)
                """,
                (clean_en, clean_pt, category, next_review, now_iso),
            )
            conn.commit()
        return True, "Chunk salvo com sucesso!"
    except sqlite3.IntegrityError:
        return False, "Esse chunk já está salvo no seu banco."


def get_due_chunks(reference_date: date | None = None) -> list[dict[str, Any]]:
    """Retorna os chunks agendados para revisão até a data de referência."""
    target_date = (reference_date or date.today()).isoformat()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM chunks
            WHERE next_review_date <= ?
            ORDER BY next_review_date ASC, stage ASC, id ASC
            """,
            (target_date,),
        ).fetchall()
        return [dict(row) for row in rows]


def get_all_chunks() -> list[dict[str, Any]]:
    """Retorna todos os chunks cadastrados ordenados por próxima revisão."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM chunks
            ORDER BY next_review_date ASC, id DESC
            """
        ).fetchall()
        return [dict(row) for row in rows]


def update_chunk_review(chunk_id: int, rating: str) -> dict[str, Any]:
    """Atualiza o estágio e próxima data de revisão de acordo com a avaliação.

    rating: 'easy' ("Fácil"), 'medium' ("Médio"), 'hard' ("Travou").
    Intervalos: 1, 3, 7 e 15 dias.
    """
    with get_connection() as conn:
        row = conn.execute(
            "SELECT stage FROM chunks WHERE id = ?", (chunk_id,)
        ).fetchone()
        current_stage = int(row["stage"]) if row else 0

        if rating == "hard":
            new_stage = 0
        elif rating == "medium":
            new_stage = 1 if current_stage == 0 else current_stage
        else:  # easy
            new_stage = min(current_stage + 1, 4)

        days = STAGE_INTERVALS.get(new_stage, 1)
        next_date = (date.today() + timedelta(days=days)).isoformat()
        now_iso = datetime.now().isoformat(timespec="seconds")

        conn.execute(
            """
            UPDATE chunks
            SET stage = ?, next_review_date = ?, last_reviewed_at = ?
            WHERE id = ?
            """,
            (new_stage, next_date, now_iso, chunk_id),
        )
        conn.commit()

    log_practice()
    return {"new_stage": new_stage, "days": days, "next_review_date": next_date}


def delete_chunk(chunk_id: int) -> None:
    """Remove um chunk pelo ID."""
    with get_connection() as conn:
        conn.execute("DELETE FROM chunks WHERE id = ?", (chunk_id,))
        conn.commit()


def start_session(scenario: str) -> int:
    """Inicia uma sessão de roleplay e retorna o ID."""
    now_iso = datetime.now().isoformat(timespec="seconds")
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO sessions (scenario, started_at, turns_count)
            VALUES (?, ?, 0)
            """,
            (scenario, now_iso),
        )
        conn.commit()
        return int(cursor.lastrowid)


def increment_session_turn(session_id: int) -> None:
    """Incrementa o contador de turnos da sessão e registra prática do dia."""
    with get_connection() as conn:
        conn.execute(
            "UPDATE sessions SET turns_count = turns_count + 1 WHERE id = ?",
            (session_id,),
        )
        conn.commit()
    log_practice()


def end_session(session_id: int) -> None:
    """Marca a sessão de roleplay como concluída."""
    now_iso = datetime.now().isoformat(timespec="seconds")
    with get_connection() as conn:
        conn.execute(
            "UPDATE sessions SET ended_at = ? WHERE id = ?",
            (now_iso, session_id),
        )
        conn.commit()
    log_practice()


def log_practice(practice_day: date | None = None) -> None:
    """Registra atividade prática no dia para cálculo do streak."""
    day_str = (practice_day or date.today()).isoformat()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO practice_logs (practice_date, activities_count)
            VALUES (?, 1)
            ON CONFLICT(practice_date)
            DO UPDATE SET activities_count = activities_count + 1
            """,
            (day_str,),
        )
        conn.commit()


def get_dashboard_metrics() -> dict[str, int]:
    """Retorna métricas simples: sessões concluídas, chunks dominados e streak."""
    with get_connection() as conn:
        sessions_row = conn.execute(
            "SELECT COUNT(*) AS total FROM sessions WHERE ended_at IS NOT NULL"
        ).fetchone()
        mastered_row = conn.execute(
            "SELECT COUNT(*) AS total FROM chunks WHERE stage >= 3"
        ).fetchone()
        logs_rows = conn.execute(
            "SELECT practice_date FROM practice_logs ORDER BY practice_date DESC"
        ).fetchall()

    completed_sessions = int(sessions_row["total"]) if sessions_row else 0
    mastered_chunks = int(mastered_row["total"]) if mastered_row else 0

    logged_dates = {
        date.fromisoformat(row["practice_date"]) for row in logs_rows
    }
    streak = 0
    cursor_day = date.today()
    if cursor_day not in logged_dates:
        cursor_day = cursor_day - timedelta(days=1)

    while cursor_day in logged_dates:
        streak += 1
        cursor_day -= timedelta(days=1)

    return {
        "completed_sessions": completed_sessions,
        "mastered_chunks": mastered_chunks,
        "streak_days": streak,
    }
