import database
import json

database.init_db()
summary = database.get_latest_session_summary()
print("Latest Session Summary in DB:")
if summary:
    print(f"Session ID: {summary['session_id']}")
    print(f"Tier: {summary['interview_tier']}")
    print(f"Summary: {summary['summary']}")
    print(f"Strengths: {summary['strengths']} (Type: {type(summary['strengths'])})")
    print(f"Weaknesses: {summary['weaknesses']} (Type: {type(summary['weaknesses'])})")
    print(f"Company Type: {summary.get('company_type')}")
    print(f"Job Track: {summary.get('job_track')}")
else:
    print("No summary found in DB.")
