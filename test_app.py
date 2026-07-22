import os
import pytest
from fastapi.testclient import TestClient
import database
from main import app, clean_json_string

client = TestClient(app)

@pytest.fixture(autouse=True)
def setup_and_teardown_db():
    """Sets up a clean test database and tears it down after tests run."""
    # Override database path to use a test database
    original_db_path = database.DB_PATH
    test_db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_history.db")
    database.DB_PATH = test_db_path
    
    # Drop existing tables to ensure clean state
    with database.get_db_connection() as conn:
        conn.execute("DROP TABLE IF EXISTS chats")
        conn.execute("DROP TABLE IF EXISTS sessions")
        conn.commit()
        
    # Initialize test database
    database.init_db()
    
    yield
    
    # Clean tables after test
    try:
        with database.get_db_connection() as conn:
            conn.execute("DROP TABLE IF EXISTS chats")
            conn.execute("DROP TABLE IF EXISTS sessions")
            conn.commit()
    except Exception:
        pass
        
    # Restore original path
    database.DB_PATH = original_db_path

def test_database_crud():
    """Tests the basic CRUD operations of the database module."""
    session_id = "session_test_123"
    
    # 1. Test Session Creation with metadata
    database.create_session(session_id, company_type="product_based", job_track="sde")
    
    # Verify metadata was saved
    with database.get_db_connection() as conn:
        row = conn.execute("SELECT company_type, job_track FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
        assert row is not None
        assert row["company_type"] == "product_based"
        assert row["job_track"] == "sde"
    
    # 2. Test Saving Messages
    database.save_message(session_id, "user", "I want to practice algorithms.")
    database.save_message(session_id, "model", "Let's optimize runtime complexity.")
    
    # 3. Test Retrieval
    history = database.get_session_history(session_id)
    assert len(history) == 2
    assert history[0]["role"] == "user"
    assert history[0]["content"] == "I want to practice algorithms."
    assert history[1]["role"] == "model"
    assert history[1]["content"] == "Let's optimize runtime complexity."

def test_database_summary_operations():
    """Tests storing and retrieving session evaluation summaries for endless memory."""
    session_id = "session_summary_test"
    database.create_session(session_id, company_type="service_based", job_track="data_analyst")
    
    # Initially, no summary exists
    latest = database.get_latest_session_summary()
    assert latest is None
    
    # Save a summary
    database.save_session_summary(
        session_id=session_id,
        summary="Candidate showed excellent awareness of tradeoffs.",
        strengths=["System Design", "Scalability"],
        weaknesses=["SQL Indexes"],
        interview_tier="Proficient"
    )
    
    # Retrieve and verify
    latest = database.get_latest_session_summary()
    assert latest is not None
    assert latest["session_id"] == session_id
    assert latest["summary"] == "Candidate showed excellent awareness of tradeoffs."
    assert "System Design" in latest["strengths"]
    assert "SQL Indexes" in latest["weaknesses"]
    assert latest["interview_tier"] == "Proficient"
    assert latest["company_type"] == "service_based"
    assert latest["job_track"] == "data_analyst"

def test_http_routes():
    """Tests the HTTP API endpoints of the FastAPI application."""
    # Test Root Page Index
    response = client.get("/")
    assert response.status_code == 200
    assert "IntervAI" in response.text
    
    # Test GET Memory (should be empty initially)
    response = client.get("/api/memory/latest")
    assert response.status_code == 200
    assert response.json() == {}
    
    # Test POST End Session with no messages
    response = client.post("/api/session/end?session_id=empty_session")
    assert response.status_code == 200
    assert response.json()["status"] == "ignored"

def test_clean_json_string():
    """Tests parsing JSON strings containing markdown fences."""
    raw_markdown = "```json\n{\"test\": 123}\n```"
    cleaned = clean_json_string(raw_markdown)
    assert cleaned == "{\"test\": 123}"
    
    raw_clean = "{\"test\": 123}"
    cleaned = clean_json_string(raw_clean)
    assert cleaned == "{\"test\": 123}"

def test_resume_upload_and_history_routes():
    """Tests the new resume uploading and session history REST endpoints."""
    session_id = "test_resume_session"
    database.create_session(session_id, company_type="product_based", job_track="sde")
    
    # 1. Upload a mock text resume
    file_content = b"Candidate John Doe. Skills: Python, SQL, System Design. Experience: SDE at Tech Corp."
    response = client.post(
        f"/api/resume/upload?session_id={session_id}",
        files={"file": ("resume.txt", file_content, "text/plain")}
    )
    assert response.status_code == 200
    assert response.json()["status"] == "success"
    
    # Verify it was saved in DB
    resume = database.get_session_resume(session_id)
    assert "John Doe" in resume
    assert "System Design" in resume
    
    # 2. Add some chat logs
    database.save_message(session_id, "user", "Hello Coach.")
    database.save_message(session_id, "model", "Hello John, let's start.")
    
    # Complete the session summary so it appears in the completed history log
    database.save_session_summary(
        session_id=session_id,
        summary="John performed well in SDE basics.",
        strengths=["Basics"],
        weaknesses=["None"],
        interview_tier="Proficient"
    )
    
    # 3. Test GET all completed sessions
    response = client.get("/api/sessions")
    assert response.status_code == 200
    sessions = response.json()
    assert len(sessions) > 0
    assert any(s["session_id"] == session_id for s in sessions)
    
    # 4. Test GET transcript
    response = client.get(f"/api/sessions/{session_id}/transcript")
    assert response.status_code == 200
    transcript = response.json()
    assert len(transcript) == 2
    assert transcript[0]["role"] == "user"
    assert transcript[0]["content"] == "Hello Coach."

    # 5. Test GET download report
    response = client.get(f"/api/sessions/{session_id}/download")
    assert response.status_code == 200
    assert "Content-Disposition" in response.headers
    assert f"attachment; filename=interview_report_{session_id}.md" in response.headers["Content-Disposition"]
    assert "# AI Interview Performance Report" in response.text
    assert "John performed well in SDE basics" in response.text
    assert "Hello Coach." in response.text

    # 6. Test DELETE session
    delete_response = client.delete(f"/api/sessions/{session_id}")
    assert delete_response.status_code == 200
    assert delete_response.json()["status"] == "success"

    # Confirm it's no longer in the list
    list_response = client.get("/api/sessions")
    assert list_response.status_code == 200
    sessions_after = list_response.json()
    assert not any(s["session_id"] == session_id for s in sessions_after)
