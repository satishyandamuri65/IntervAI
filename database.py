import sqlite3
import json
import os
from typing import List, Dict, Optional

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "history.db")

def get_db_connection() -> sqlite3.Connection:
    """Creates and returns a connection to the SQLite database with WAL and 30s timeout."""
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
    except Exception:
        pass # Fallback if database is read-only or in testing environment that blocks pragmas
    return conn

def init_db() -> None:
    """Initializes the database tables if they do not exist."""
    with get_db_connection() as conn:
        # Create sessions table with company_type and job_track fields
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                summary TEXT,
                strengths TEXT, -- JSON array of strings
                weaknesses TEXT, -- JSON array of strings
                interview_tier TEXT, -- e.g., Junior, Mid, Senior, Lead
                company_type TEXT,
                job_track TEXT,
                completed INTEGER DEFAULT 0
            )
        """)
        # Create chats table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS chats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT,
                role TEXT, -- 'user' or 'model'
                content TEXT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (session_id) REFERENCES sessions (session_id)
            )
        """)
        
        # Add resume_text column if it does not already exist
        try:
            conn.execute("ALTER TABLE sessions ADD COLUMN resume_text TEXT")
        except sqlite3.OperationalError:
            # Column already exists
            pass
            
        conn.commit()

def create_session(session_id: str, company_type: Optional[str] = None, job_track: Optional[str] = None) -> None:
    """Creates a new session record if it doesn't already exist, or updates its metadata."""
    with get_db_connection() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO sessions (session_id, company_type, job_track) VALUES (?, ?, ?)",
            (session_id, company_type, job_track)
        )
        if company_type or job_track:
            conn.execute(
                "UPDATE sessions SET "
                "company_type = COALESCE(?, company_type), "
                "job_track = COALESCE(?, job_track) "
                "WHERE session_id = ?",
                (company_type, job_track, session_id)
            )
        conn.commit()

def save_message(session_id: str, role: str, content: str) -> None:
    """Saves a single chat message to the chats table. Auto-creates session if missing."""
    with get_db_connection() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO sessions (session_id) VALUES (?)",
            (session_id,)
        )
        conn.execute(
            "INSERT INTO chats (session_id, role, content) VALUES (?, ?, ?)",
            (session_id, role, content)
        )
        conn.commit()

def get_session_history(session_id: str) -> List[Dict[str, str]]:
    """Retrieves all chat messages for a specific session sorted by order of creation."""
    with get_db_connection() as conn:
        rows = conn.execute(
            "SELECT role, content, timestamp FROM chats WHERE session_id = ? ORDER BY id ASC",
            (session_id,)
        ).fetchall()
        return [dict(row) for row in rows]

def get_latest_session_summary() -> Optional[Dict]:
    """Retrieves the performance snapshot of the most recent completed interview session."""
    with get_db_connection() as conn:
        row = conn.execute(
            "SELECT session_id, summary, strengths, weaknesses, interview_tier, company_type, job_track "
            "FROM sessions "
            "WHERE completed = 1 AND summary IS NOT NULL "
            "ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
        if row:
            data = dict(row)
            try:
                data['strengths'] = json.loads(data['strengths']) if data['strengths'] else []
            except Exception:
                data['strengths'] = []
            try:
                data['weaknesses'] = json.loads(data['weaknesses']) if data['weaknesses'] else []
            except Exception:
                data['weaknesses'] = []
            return data
        return None

def save_session_summary(session_id: str, summary: str, strengths: List[str], weaknesses: List[str], interview_tier: str) -> None:
    """Updates the summary and performance metrics of a session and marks it completed."""
    with get_db_connection() as conn:
        conn.execute(
            "UPDATE sessions SET summary = ?, strengths = ?, weaknesses = ?, interview_tier = ?, completed = 1 "
            "WHERE session_id = ?",
            (summary, json.dumps(strengths), json.dumps(weaknesses), interview_tier, session_id)
        )
        conn.commit()

def save_session_resume(session_id: str, resume_text: str) -> None:
    """Saves the parsed resume text for a specific session."""
    with get_db_connection() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO sessions (session_id) VALUES (?)",
            (session_id,)
        )
        conn.execute(
            "UPDATE sessions SET resume_text = ? WHERE session_id = ?",
            (resume_text, session_id)
        )
        conn.commit()

def get_session_resume(session_id: str) -> Optional[str]:
    """Retrieves the resume text associated with a session."""
    with get_db_connection() as conn:
        row = conn.execute("SELECT resume_text FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
        if row:
            return row["resume_text"]
    return None

def delete_session(session_id: str) -> None:
    """Deletes a session and all its associated chat messages from the database."""
    with get_db_connection() as conn:
        conn.execute("DELETE FROM chats WHERE session_id = ?", (session_id,))
        conn.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))
        conn.commit()
