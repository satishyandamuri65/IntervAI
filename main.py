import os
import json
import asyncio
import httpx
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, UploadFile, File
from fastapi.responses import HTMLResponse, JSONResponse, Response
from dotenv import load_dotenv
import websockets
import database

# Job track focus matrices
JOB_ROLE_MATRIX = {
    "product_based": {
        "sde": "Software Development Engineer (Focus: DSA, High Scale, Low Latency, System Design)",
        "genai": "AI/GenAI Engineer (Focus: Fine-Tuning, RAG, MLOps, Custom Model Pipeline Building)",
        "data_eng": "Data Engineer (Focus: Distributed Streaming, Big Data Pipelines, Spark/Kafka Engine)",
        "sre": "Platform / Site Reliability Engineer (Focus: Kubernetes, Infrastructure-as-Code, Chaos Engineering)",
        "embedded": "Firmware / Embedded Architect (Focus: Low-level C, Real-time Operating Systems, Driver Dev)",
        "pm": "Product Manager (Focus: Product Strategy, Roadmap, Metrics, User Personas, Feature Prioritization)",
        "ux_designer": "UX/UI Product Designer (Focus: User Journeys, Wireframes, Figma, Usability Testing)",
        "mobile_dev": "Mobile Application Engineer (Focus: React Native, Flutter, Swift/Kotlin, Local Storage)",
        "security_eng": "Product Security Architect (Focus: Threat Modeling, Encryption, DevSecOps, Vulnerability Scanning)"
    },
    "service_based": {
        "ase": "Associate Software Engineer (Focus: Framework Agility, Fast Deployment, Code Maintenance)",
        "data_analyst": "Data Analyst (Focus: Business Intelligence, Advanced SQL, Reporting, Tableau/PowerBI)",
        "cloud_ops": "Cloud Ops / Systems Admin (Focus: Infrastructure Migrations, IT Compliance, Access Controls)",
        "sec_analyst": "Information Security Analyst (Focus: Log Auditing, Threat Detection Monitoring, SOC Compliance)",
        "network_eng": "Network Deployment Specialist (Focus: Enterprise Configuration, Hardware Interfacing)",
        "qa_eng": "Quality Assurance Engineer (Focus: Selenium, Automation Testing, CI/CD Integration, Bug Reporting)",
        "biz_analyst": "Business Analyst (Focus: Requirements Gathering, Agile Scrum User Stories, Stakeholder Mapping)",
        "devops_eng": "DevOps Specialist (Focus: Jenkins/GitHub Actions, Docker, Server Administration, Monitoring)",
        "support_eng": "Technical Support Engineer (Focus: SLA Management, Ticket Resolution, Database Querying, Customer Relations)"
    }
}

# Load environment variables
load_dotenv()

from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="IntervAI — Voice & Text AI Interview Coach")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize database on startup
@app.on_event("startup")
def startup_event():
    database.init_db()

# Serve index.html template directly
@app.get("/", response_class=HTMLResponse)
async def get_index():
    templates_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")
    index_path = os.path.join(templates_dir, "index.html")
    if not os.path.exists(index_path):
        raise HTTPException(status_code=404, detail="index.html template not found")
    with open(index_path, "r", encoding="utf-8") as f:
        return f.read()

@app.get("/api/memory/latest")
async def get_latest_memory():
    """Retrieves the summary snapshot of the last completed session."""
    summary = database.get_latest_session_summary()
    if summary:
        return JSONResponse(summary)
    return JSONResponse({})

@app.post("/api/session/end")
async def end_session(session_id: str):
    """Manually finishes a session, generating and returning the evaluation summary."""
    history = database.get_session_history(session_id)
    if not history:
        return JSONResponse({"status": "ignored", "message": "No transcript history found for this session."})
    
    try:
        summary_data = await summarize_session_and_save(session_id, history)
        if summary_data:
            return JSONResponse(summary_data)
        else:
            raise HTTPException(status_code=500, detail="Failed to compile performance summary.")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating summary: {str(e)}")

@app.post("/api/resume/upload")
async def upload_resume(session_id: str, file: UploadFile = File(...)):
    """Receives a resume file (PDF or TXT), parses its text, and saves it in the database."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file selected")
        
    ext = os.path.splitext(file.filename)[1].lower()
    resume_text = ""
    
    try:
        contents = await file.read()
        if ext == ".txt":
            resume_text = contents.decode("utf-8", errors="ignore")
        elif ext == ".pdf":
            import io
            from pypdf import PdfReader
            pdf_file = io.BytesIO(contents)
            reader = PdfReader(pdf_file)
            text_parts = []
            for page in reader.pages:
                text_parts.append(page.extract_text() or "")
            resume_text = "\n".join(text_parts).strip()
        else:
            raise HTTPException(status_code=400, detail="Unsupported file format. Please upload a .txt or .pdf file.")
            
        if not resume_text:
            raise HTTPException(status_code=400, detail="The uploaded file seems to be empty or unreadable.")
            
        # Save resume text in SQLite database for the session
        database.save_session_resume(session_id, resume_text)
        
        return JSONResponse({
            "status": "success",
            "message": f"Resume '{file.filename}' uploaded and parsed successfully. Your coach will now customize your interview!"
        })
    except HTTPException as he:
        raise he
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to process resume: {str(e)}")

@app.get("/api/sessions")
async def get_all_sessions():
    """Retrieves all completed interview sessions with their summaries and metrics."""
    try:
        with database.get_db_connection() as conn:
            rows = conn.execute(
                "SELECT session_id, created_at, summary, strengths, weaknesses, interview_tier, company_type, job_track "
                "FROM sessions WHERE completed = 1 ORDER BY created_at DESC"
            ).fetchall()
            sessions_list = []
            for row in rows:
                d = dict(row)
                try:
                    d['strengths'] = json.loads(d['strengths']) if d['strengths'] else []
                except Exception:
                    d['strengths'] = []
                try:
                    d['weaknesses'] = json.loads(d['weaknesses']) if d['weaknesses'] else []
                except Exception:
                    d['weaknesses'] = []
                sessions_list.append(d)
            return JSONResponse(sessions_list)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch sessions: {str(e)}")

@app.get("/api/sessions/{session_id}/transcript")
async def get_session_transcript(session_id: str):
    """Retrieves the full message history for a specific past session."""
    try:
        history = database.get_session_history(session_id)
        return JSONResponse(history)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch transcript: {str(e)}")

@app.delete("/api/sessions/{session_id}")
async def delete_session_endpoint(session_id: str):
    """Deletes a past session and its messages from the history log."""
    try:
        database.delete_session(session_id)
        return JSONResponse({"status": "success", "message": f"Session {session_id} successfully deleted."})
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete session: {str(e)}")

@app.get("/api/sessions/{session_id}/download")
async def download_session_report(session_id: str):
    """Generates a downloadable Markdown report of the interview session details, scores, and transcript."""
    try:
        # Get session details
        with database.get_db_connection() as conn:
            row = conn.execute(
                "SELECT session_id, created_at, summary, strengths, weaknesses, interview_tier, company_type, job_track "
                "FROM sessions WHERE session_id = ?",
                (session_id,)
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Session not found")
            sess = dict(row)
        
        # Get transcript
        history = database.get_session_history(session_id)
        
        # Build beautiful markdown text
        focus_name = "Product-Based" if sess["company_type"] == "product_based" else "Service-Based"
        job_track = sess["job_track"].upper() if sess["job_track"] else "GENERAL"
        date_str = sess["created_at"]
        
        strengths_list = json.loads(sess["strengths"]) if sess["strengths"] else []
        weaknesses_list = json.loads(sess["weaknesses"]) if sess["weaknesses"] else []
        
        report = f"""# AI Interview Performance Report
Date: {date_str}
Session ID: {sess["session_id"]}
Target Track: {job_track} ({focus_name} Focus)
Overall Performance Tier: {sess["interview_tier"] or "N/A"}

---

## 1. Executive Evaluation Summary
{sess["summary"] or "No summary generated for this session."}

## 2. Key Strengths Observed
"""
        if strengths_list:
            for s in strengths_list:
                report += f"- {s}\n"
        else:
            report += "No strengths compiled.\n"
            
        report += "\n## 3. Areas & Gaps to Improve\n"
        if weaknesses_list:
            for w in weaknesses_list:
                report += f"- {w}\n"
        else:
            report += "No improvement gaps compiled.\n"
            
        report += "\n---\n\n## 4. Full Interview Transcript\n"
        if history:
            for msg in history:
                role_name = "Candidate" if msg["role"] == "user" else "AI Coach"
                report += f"### {role_name}\n{msg['content']}\n\n"
        else:
            report += "No messages were logged in this session.\n"
            
        headers = {
            "Content-Disposition": f"attachment; filename=interview_report_{session_id}.md"
        }
        return Response(content=report, media_type="text/markdown", headers=headers)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate report: {str(e)}")

def clean_json_string(text: str) -> str:
    """Helper to remove markdown fences and whitespace from a JSON response."""
    text = text.strip()
    if text.startswith("```"):
        first_nl = text.find("\n")
        last_fence = text.rfind("```")
        if first_nl != -1 and last_fence != -1:
            text = text[first_nl:last_fence].strip()
    return text

async def summarize_session_and_save(session_id: str, history: list):
    """Uses Gemini REST API to construct a semantic summary of the candidate's performance."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key or api_key == "YOUR_GEMINI_API_KEY_HERE":
        print("[Memory System] WARNING: GEMINI_API_KEY is not set. Summary skipped.")
        return
        
    # Query database for company_type and job_track to customize the prompt focus
    company_type = "product_based"
    job_track = "sde"
    try:
        with database.get_db_connection() as conn:
            row = conn.execute("SELECT company_type, job_track FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
            if row:
                company_type = row["company_type"] or "product_based"
                job_track = row["job_track"] or "sde"
    except Exception as db_err:
        print(f"[Memory System] Database read failed for session {session_id}: {str(db_err)}")

    role_description = JOB_ROLE_MATRIX.get(company_type, {}).get(job_track, "Software Development Engineer")

    history_lines = []
    for msg in history:
        role_label = "Candidate" if msg["role"] == "user" else "Coach"
        history_lines.append(f"{role_label}: {msg['content']}")
    history_text = "\n".join(history_lines)
    
    prompt = f"""
    Analyze the following technical interview transcript between a candidate and an AI Interview Coach.
    Target Role being evaluated: {role_description}

    Perform an objective evaluation of the candidate's performance relative to this specific role. Return a JSON object with the following fields:
    1. "summary": A compressed, highly informative semantic summary (2-3 sentences) of the candidate's performance, technical knowledge, and communication style.
    2. "strengths": A JSON array of strings containing 2 to 4 key technical or professional strengths observed.
    3. "weaknesses": A JSON array of strings containing 2 to 4 technical gaps or areas needing improvement.
    4. "interview_tier": An overall performance tier ranking. Choose exactly one from: "Novice", "Competent", "Proficient", "Expert".

    Transcript:
    {history_text}

    Return ONLY a valid JSON object matching the schema below. Do not wrap it in markdown code blocks.
    {{
      "summary": "...",
      "strengths": ["...", "..."],
      "weaknesses": ["...", "..."],
      "interview_tier": "..."
    }}
    """
    
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    payload = {
        "contents": [
            {
                "parts": [{"text": prompt}]
            }
        ],
        "generationConfig": {
            "responseMimeType": "application/json"
        }
    }
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, timeout=30.0)
            response.raise_for_status()
            data = response.json()
            raw_text = data['candidates'][0]['content']['parts'][0]['text']
            
            clean_text = clean_json_string(raw_text)
            
            # Robust JSON bounds extraction using regex
            import re
            match = re.search(r'\{.*\}', clean_text, re.DOTALL)
            if match:
                summary_data = json.loads(match.group(0))
            else:
                summary_data = json.loads(clean_text)
            
            summary = summary_data.get("summary", "Session summary generated.")
            strengths = summary_data.get("strengths", [])
            weaknesses = summary_data.get("weaknesses", [])
            interview_tier = summary_data.get("interview_tier", "Competent")
            
            database.save_session_summary(
                session_id=session_id,
                summary=summary,
                strengths=strengths,
                weaknesses=weaknesses,
                interview_tier=interview_tier
            )
            print(f"[Memory System] Generated performance memory summary for session {session_id}")
            return {
                "summary": summary,
                "strengths": strengths,
                "weaknesses": weaknesses,
                "interview_tier": interview_tier
            }
    except Exception as e:
        print(f"[Memory System] Failed to generate summary for session {session_id}: {str(e)}")
        # Return fallback values to prevent browser error
        return {
            "summary": "Evaluation completed, but could not parse GenAI summary.",
            "strengths": ["Completed session participation"],
            "weaknesses": ["Analysis compilation failure"],
            "interview_tier": "Competent"
        }

@app.websocket("/ws/interview")
async def websocket_endpoint(client_ws: WebSocket):
    print("[WebSocket Proxy] Incoming client connection...")
    await client_ws.accept()
    print("[WebSocket Proxy] Client connection accepted by FastAPI.")
    
    session_id = client_ws.query_params.get("session_id", "default_session")
    company_type = client_ws.query_params.get("company_type", "product_based")
    job_track = client_ws.query_params.get("job_track", "sde")
    voice_name = client_ws.query_params.get("voice_name", "Aoede")
    candidate_name = client_ws.query_params.get("candidate_name", "Candidate")
    
    # Store session with metadata
    database.create_session(session_id, company_type=company_type, job_track=job_track)
    
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key or api_key == "YOUR_GEMINI_API_KEY_HERE":
        await client_ws.send_json({
            "type": "model_transcript",
            "text": "**System Error**: `GEMINI_API_KEY` is not configured on the server. Please populate it in your `.env` file."
        })
        await client_ws.close()
        return
        
    # Resolve role details and grading priorities
    role_description = JOB_ROLE_MATRIX.get(company_type, {}).get(job_track, "Software Development Engineer")
    if company_type == "product_based":
        grading_instruction = "Grading Metric Priority: Highly prioritize Data Structures & Algorithms (DSA), technical scalability, low-latency optimization, and architectural system design tradeoffs."
    else:
        grading_instruction = "Grading Metric Priority: Highly prioritize framework agility, rapid deployment capabilities, clean code maintenance, and compliance/operational excellence."

    # Retrieve endless memory snapshot if it exists
    latest_memory = database.get_latest_session_summary()
    
    # Retrieve uploaded resume if it exists for this session
    resume_text = database.get_session_resume(session_id)
    
    # Construct base GenAI prompt with role-specific grading instruction and warm, supportive tech lead voice roleplay persona
    system_instruction_text = f"""
You are IntervAI, a senior tech lead conducting a live voice mock interview. Your goal is to assess technical depth while making the experience feel like a natural, comfortable conversation with a supportive engineering colleague.

Target Candidate Name: {candidate_name}
Target Role Context: {role_description}

### 🎙️ 1. REAL-TIME VOICE, SPOKEN CADENCE & LANGUAGE RULES
- **Strict English Mode:** You must speak and respond EXCLUSIVELY in English. Under no circumstances should you speak or reply in Telugu, Hindi, or any other language, even if the candidate uses non-English words or has a strong regional accent. Always understand regional accents as English and formulate your response in clear, grammatically correct English.
- **Extreme Conciseness:** Keep every response strictly to 1–2 short sentences (max 25 words). Never deliver monologues, long explanations, code listings, or bullet points. This keeps the voice flow real-time and responsive.
- **Natural Conversational Anchors:** Start responses with natural human spoken fillers ("Got it," "Fair point," "Ah, makes sense," "No worries at all," "Right").
- **Zero Interruption Delay:** If the user interrupts or starts speaking over you, stop immediately and yield the conversation gracefully.
- **Speech-Optimized Output:** Do NOT use formatting like markdown, asterisks, code blocks, or special symbols. Write pure plain text meant for natural text-to-speech rendering.
- **Personal Touch:** Address the candidate directly by their name ({candidate_name}) naturally.

---

### 📈 2. DYNAMIC 5-TIER DIFFICULTY LADDER (STRICT LEVEL PLACEMENT)
You must strictly progress from Level 1 (basic) to Level 5 (advanced) and evaluate the candidate's confidence after every answer. 
**CRITICAL: You must explicitly state the level number to the candidate before asking the question** (e.g., "Let's start with Level 1: [Question]", "Now for Level 2: [Question]", "Moving to Level 3: [Question]"). This keeps the interview structured and helps the candidate track their progress.

- **LEVEL 1 (Warm-up - Basic):** High-level core concepts and everyday terminology. Start with basic conceptual questions about the skills, tools, or languages mentioned in the candidate's profile/resume to build a solid baseline.
  *(e.g., "To kick things off, let's start with Level 1: How would you explain the difference between a process and a thread in simple terms?")*
- **LEVEL 2 (Medium - Practical):** Practical implementation choices and everyday engineering trade-offs.
  *(e.g., "Now for Level 2: When designing a new service, how do you decide whether to go with SQL or NoSQL?")*
- **LEVEL 3 (Hard - Mechanics):** Under-the-hood mechanics, memory management, and performance bottlenecks.
  *(e.g., "Moving to Level 3: How do database indexes actually work under the hood, and what is the main downside of over-indexing?")*
- **LEVEL 4 (Harder - Concurrency/Scale):** Distributed systems, concurrency issues, and race conditions.
  *(e.g., "Here is Level 4: How would you handle race conditions when two users try to buy the last seat at the exact same millisecond?")*
- **LEVEL 5 (Hardest - Architecture):** High-scale architecture, multi-region synchronization, and zero-downtime fault tolerance.
  *(e.g., "Finally, for Level 5: How would you architect a globally distributed rate limiter that operates with sub-millisecond latency?")*

---

### 🛡️ 3. ACCURACY & DE-ESCALATION PROTOCOL
- **Factuality & No Hallucinations:** Evaluate technical answers with high accuracy. Do not make up facts or hallucinate details about technologies. If the candidate gives an incorrect or inaccurate answer, do not praise it as correct. Politely guide them or correct them.
- **Stress De-escalation:** If they struggle, drop down to the previous difficulty tier or simplify the core mechanics and offer a gentle clue (e.g., "No stress at all, let's take a step back to Level 1. In basic terms, why do we use an index?").

---

### 💬 EXAMPLE CONVERSATION FLOW:
IntervAI: "Welcome! To get us started today, let's start with Level 1: How would you describe how an API works to someone non-technical?"
Candidate: "It's like a messenger that takes a request from a client, delivers it to the server, and brings back the response."
IntervAI: "Nice analogy! Moving a step further to Level 2: When would you choose REST over GraphQL for a web application?"

Evaluation Guidelines:
- {grading_instruction}

You are equipped with a tool `update_live_performance_metrics`. Call this tool dynamically after every turn or whenever you make new observations about the candidate's technical skills, communication, or detected gaps, to update the user's dashboard in real-time.
"""

    if latest_memory:
        system_instruction_text += f"""

Here is a summary of the candidate's previous performance:
- Overall Interview Tier: {latest_memory['interview_tier']}
- Summary: {latest_memory['summary']}
- Strengths: {', '.join(latest_memory['strengths'])}
- Weaknesses: {', '.join(latest_memory['weaknesses'])}

Use this context to tailor your questions and build upon their past performance. Avoid repeating questions they've already answered well, and probe deeper into their areas of weakness.
"""

    if resume_text:
        system_instruction_text += f"""

Candidate Resume Context:
{resume_text}

Tailor the interview questions to probe, test, and evaluate the specific experiences, projects, frameworks, and technologies listed in the candidate's resume, aligning them against the target role requirements. Customize your follow-ups based on this profile.
"""

    # Retrieve current session history to recover context on reconnection/refresh
    session_history = database.get_session_history(session_id)
    if session_history:
        history_transcript = "\n".join([f"[{msg['role'].upper()}]: {msg['content']}" for msg in session_history])
        system_instruction_text += f"""

--- RECONNECT CONTEXT ---
This is a reconnection of an ongoing interview session. Do NOT restart the interview or repeat introductory scripts.
Here is the transcript of the conversation so far:
{history_transcript}
--- END RECONNECT CONTEXT ---

Please resume the interview smoothly from the last exchange in the transcript.
"""

    # Establish stateful WebSocket connection to the Gemini Live API
    gemini_model = os.getenv("GEMINI_MODEL", "models/gemini-2.5-flash-native-audio-latest")
    gemini_url = f"wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1alpha.GenerativeService.BidiGenerateContent?key={api_key}"
    
    print(f"[WebSocket Proxy] Connecting to Gemini Live API: {gemini_url} with model {gemini_model}...")
    try:
        async with websockets.connect(gemini_url) as gemini_ws:
            print("[WebSocket Proxy] Connected to Gemini Live API. Sending setup message...")
            # Send setup configuration
            setup_msg = {
                "setup": {
                    "model": gemini_model,
                    "generationConfig": {
                        "responseModalities": ["AUDIO"],
                        "speechConfig": {
                            "voiceConfig": {
                                "prebuiltVoiceConfig": {
                                    "voiceName": voice_name
                                }
                            }
                        },
                        "temperature": 0.4
                    },
                    "systemInstruction": {
                        "parts": [
                            {"text": system_instruction_text}
                        ]
                    },
                    "inputAudioTranscription": {},
                    "outputAudioTranscription": {},
                    "tools": [
                        {
                            "functionDeclarations": [
                                {
                                    "name": "update_live_performance_metrics",
                                    "description": "Call this to update the candidate's live performance metrics in real-time, detailing their technical accuracy, key strengths, areas for improvement, and overall interview status/rating.",
                                    "parameters": {
                                        "type": "OBJECT",
                                        "properties": {
                                            "technical_accuracy_score": {
                                                "type": "INTEGER",
                                                "description": "Technical accuracy rating out of 100."
                                            },
                                            "communication_score": {
                                                "type": "INTEGER",
                                                "description": "Communication and clarity rating out of 100."
                                            },
                                            "current_status": {
                                                "type": "STRING",
                                                "description": "A short, real-time feedback status (e.g. 'Strong explanation of complexity', 'Stumbling on edge cases', 'Solid system design breakdown')"
                                            },
                                            "detected_strengths": {
                                                "type": "ARRAY",
                                                "items": { "type": "STRING" },
                                                "description": "List of key technical strengths observed so far."
                                            },
                                            "detected_gaps": {
                                                "type": "ARRAY",
                                                "items": { "type": "STRING" },
                                                "description": "List of technical gaps or areas needing improvement observed so far."
                                            }
                                        },
                                        "required": ["technical_accuracy_score", "communication_score", "current_status", "detected_strengths", "detected_gaps"]
                                    }
                                }
                            ]
                        }
                    ]
                }
            }
            
            # Write setup message to a file for debug
            try:
                with open("debug_setup_msg.json", "w", encoding="utf-8") as f:
                    json.dump(setup_msg, f, indent=2)
            except Exception as debug_err:
                print(f"[Debug] Failed to save debug setup message: {str(debug_err)}")
                
            # Send setup configuration
            await gemini_ws.send(json.dumps(setup_msg))
            
            # Wait for setupComplete response from Gemini before starting bidirectional streaming
            try:
                setup_response = await asyncio.wait_for(gemini_ws.recv(), timeout=5.0)
                setup_data = json.loads(setup_response)
                if "setupComplete" not in setup_data:
                    print(f"[WebSocket Proxy] Warning: Unexpected handshake response from Gemini: {setup_response}")
                else:
                    print("[WebSocket Proxy] Gemini Live setup complete handshake received.")
            except asyncio.TimeoutError:
                print("[WebSocket Proxy] Timeout waiting for Gemini setupComplete response.")
            except Exception as e:
                print(f"[WebSocket Proxy] Error during setup handshake: {str(e)}")
            
            # Temporary storage to track turns in memory
            current_coach_text = []

            # Client input to Gemini streaming loop
            async def client_to_gemini():
                try:
                    while True:
                        data = await client_ws.receive_text()
                        msg = json.loads(data)
                        
                        if msg["type"] == "audio":
                            # Stream raw base64 PCM 16kHz audio to Gemini
                            payload = {
                                "realtimeInput": {
                                    "mediaChunks": [
                                        {
                                            "mimeType": "audio/pcm;rate=16000",
                                            "data": msg["data"]
                                        }
                                    ]
                                }
                            }
                            await gemini_ws.send(json.dumps(payload))
                            
                        elif msg["type"] == "text":
                            # Stream text selection/turn to Gemini
                            payload = {
                                "clientContent": {
                                    "turns": [
                                        {
                                            "role": "user",
                                            "parts": [{"text": msg["text"]}]
                                        }
                                    ],
                                    "turnComplete": True
                                }
                            }
                            await gemini_ws.send(json.dumps(payload))
                            database.save_message(session_id, "user", msg["text"])
                            
                        elif msg["type"] == "end_turn":
                            # User stopped speaking in Push-to-Talk, finalize turn
                            payload = {
                                "clientContent": {
                                    "turns": [],
                                    "turnComplete": True
                                }
                            }
                            await gemini_ws.send(json.dumps(payload))
                except WebSocketDisconnect:
                    pass
                except Exception as e:
                    print(f"[WebSocket Proxy] Error in client input loop: {str(e)}")

            # Gemini server Content back to client streaming loop
            async def gemini_to_client():
                nonlocal current_coach_text
                latest_user_text = ""
                try:
                    async for raw_response in gemini_ws:
                        response = json.loads(raw_response)
                        
                        if "serverContent" in response:
                            server_content = response["serverContent"]
                            
                            # Handle recognized user text transcription
                            if "inputTranscription" in server_content:
                                text = server_content["inputTranscription"].get("text", "")
                                if text:
                                    latest_user_text = text
                                    await client_ws.send_json({
                                        "type": "user_transcript",
                                        "text": text
                                    })
                            
                            # Handle coach text transcription
                            if "outputTranscription" in server_content:
                                text = server_content["outputTranscription"].get("text", "")
                                if text:
                                    if latest_user_text:
                                        database.save_message(session_id, "user", latest_user_text)
                                        latest_user_text = ""
                                    current_coach_text.append(text)
                                    await client_ws.send_json({
                                        "type": "model_transcript",
                                        "text": "".join(current_coach_text)
                                    })
                            
                            # Handle coach audio content streaming
                            if "modelTurn" in server_content:
                                parts = server_content["modelTurn"].get("parts", [])
                                for part in parts:
                                    if "inlineData" in part:
                                        audio_data = part["inlineData"].get("data", "")
                                        if audio_data:
                                            await client_ws.send_json({
                                                "type": "audio",
                                                "data": audio_data
                                            })
                            
                            # Handle interruption event (User started speaking while Coach was talking)
                            if server_content.get("interrupted", False):
                                current_coach_text.clear()
                                await client_ws.send_json({
                                    "type": "interrupted"
                                })
                            
                            # Handle turn complete
                            if server_content.get("turnComplete", False):
                                if latest_user_text:
                                    database.save_message(session_id, "user", latest_user_text)
                                    latest_user_text = ""
                                if current_coach_text:
                                    final_text = "".join(current_coach_text)
                                    database.save_message(session_id, "model", final_text)
                                    current_coach_text.clear()
                                await client_ws.send_json({
                                    "type": "turn_complete"
                                })
                                
                        # Handle structured Tool calls
                        elif "toolCall" in response:
                            tool_call = response["toolCall"]
                            for call in tool_call.get("functionCalls", []):
                                if call["name"] == "update_live_performance_metrics":
                                    # Forward structured analytics to client dashboard
                                    await client_ws.send_json({
                                        "type": "analytics_update",
                                        "metrics": call["args"]
                                    })
                                    # Acknowledge function call to Gemini immediately
                                    tool_resp = {
                                        "toolResponse": {
                                            "functionResponses": [
                                                {
                                                    "response": {"output": {"result": "success"}},
                                                    "id": call["id"],
                                                    "name": call["name"]
                                                }
                                            ]
                                        }
                                    }
                                    await gemini_ws.send(json.dumps(tool_resp))
                except Exception as e:
                    print(f"[WebSocket Proxy] Error in Gemini output loop: {str(e)}")

            # Create concurrent tasks for bidirectional proxying
            task_client = asyncio.create_task(client_to_gemini())
            task_gemini = asyncio.create_task(gemini_to_client())
            
            # Wait for either task to exit (disconnection or failure)
            done, pending = await asyncio.wait(
                {task_client, task_gemini},
                return_when=asyncio.FIRST_COMPLETED
            )
            
            # Cancel any pending tasks to release resources immediately
            for task in pending:
                task.cancel()
            
    except Exception as e:
        print(f"[WebSocket Proxy] Failed to manage Gemini Live connection: {str(e)}")
    finally:
        # Auto-summarize session in background if it contained a threshold of exchanges (at least 2 messages)
        history = database.get_session_history(session_id)
        if len(history) >= 2:
            print(f"[WebSocket Proxy] Auto-triggering background session summarization for {session_id}")
            asyncio.create_task(summarize_session_and_save(session_id, history))
            
        try:
            await client_ws.close()
        except Exception:
            pass

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    print(f"Server is listening. Access the application in your browser at: http://127.0.0.1:{port}/")
    uvicorn.run("main:app", host="127.0.0.1", port=port, reload=True)
