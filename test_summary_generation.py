import os
import json
import asyncio
import httpx
from dotenv import load_dotenv

load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")

async def test_summarizer(model_name):
    print(f"\nTesting REST summary generation using model: {model_name}...")
    
    mock_history = [
        {"role": "user", "content": "Hello, I am candidate SDE. Can you ask me about sorting algorithms?"},
        {"role": "model", "content": "Sure! Explain the difference between Merge Sort and Quick Sort, including their time complexities."},
        {"role": "user", "content": "Merge Sort is stable and takes O(N log N) in all cases. Quick Sort is unstable but is in-place and takes O(N^2) in worst case, but average O(N log N)."},
        {"role": "model", "content": "Excellent comparison. Let's talk about scalability next."}
    ]
    
    history_lines = []
    for msg in mock_history:
        role_label = "Candidate" if msg["role"] == "user" else "Coach"
        history_lines.append(f"{role_label}: {msg['content']}")
    history_text = "\n".join(history_lines)
    
    prompt = f"""
    Analyze the following technical interview transcript between a candidate and an AI Interview Coach.
    Perform an objective evaluation and return a JSON object with the following fields:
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
    
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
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
            response = await client.post(url, json=payload, timeout=20.0)
            print(f"  HTTP Response Code: {response.status_code}")
            if response.status_code != 200:
                print(f"  Error Response: {response.text}")
                return False
            
            data = response.json()
            raw_text = data['candidates'][0]['content']['parts'][0]['text']
            print(f"  Raw response text from Gemini:\n{raw_text}\n")
            
            # Test robust parser
            import re
            match = re.search(r'\{.*\}', raw_text.strip(), re.DOTALL)
            if match:
                parsed = json.loads(match.group(0))
                print(f"  SUCCESSFULLY Parsed JSON: {parsed}")
                return True
            else:
                print("  FAILED to locate JSON bounds in response text.")
                return False
    except Exception as e:
        print(f"  EXCEPTION: {str(e)}")
        return False

async def main():
    # Test both flash and pro
    await test_summarizer("gemini-2.5-flash")
    await test_summarizer("gemini-2.5-pro")

if __name__ == "__main__":
    asyncio.run(main())
