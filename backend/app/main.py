import os
import uuid
import json
import asyncio
from fastapi import FastAPI, UploadFile, File, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from app.cognee.interaction import remember_interaction
from app.cognee.recall import search_candidates as cognee_search_candidates
from app.cognee.improve import improve_memory
from app.cognee.forget import delete_all_candidates
from .schemas import UploadResponse, SearchRequest, SearchResponse, CandidateNode, ChatRequest, ChatResponse, FeedbackRequest
from .utils import (
    extract_text_from_pdf,
    build_candidate_summary,
    load_registered_candidates,
    now_iso,
    parse_resume_with_ai,
    register_candidate,
    store_candidate_memory,
    UPLOAD_DIR,
)

# Scoring is optional — if GEMINI_API_KEY is missing the import succeeds
# (lazy-init client) and individual calls gracefully return match_score=None.
try:
    from app.llm.scoring import score_candidate_against_query as _score_fn
    _scoring_available = True
except Exception as _score_import_err:
    print(f"Scoring unavailable: {_score_import_err}")
    _scoring_available = False
    async def _score_fn(query, name, summary, skills):
        return {"match_score": None, "reasoning": "Scoring module unavailable.", "matched_nodes": []}

load_dotenv()

app = FastAPI(
    title='RecruitAIr API',
    description='Backend for RecruitAIr with resume ingestion, candidate memory, and search.',
    version='0.1.0'
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=['*'],
    allow_credentials=True,
    allow_methods=['*'],
    allow_headers=['*'],
)


def candidate_to_dict(candidate: CandidateNode) -> dict:
    if hasattr(candidate, 'model_dump'):
        return candidate.model_dump()
    return candidate.dict()


MOCK_CANDIDATES = [CandidateNode(**candidate) for candidate in load_registered_candidates()]

@app.get('/')
async def root():
    return {'success': True, 'message': 'RecruitAIr backend is running.'}

@app.post('/upload', response_model=UploadResponse)
async def upload_resume(background_tasks: BackgroundTasks, file: UploadFile = File(...)):
    if file.content_type != 'application/pdf':
        raise HTTPException(status_code=400, detail='Only PDF files are accepted.')

    file_id = str(uuid.uuid4())
    file_path = os.path.join(UPLOAD_DIR, f'{file_id}.pdf')
    source_filename = file.filename or f'{file_id}.pdf'

    with open(file_path, 'wb') as buffer:
        buffer.write(await file.read())

    text = extract_text_from_pdf(file_path)
    if not text.strip():
        raise HTTPException(status_code=400, detail='Could not extract text from this PDF.')

    summary = build_candidate_summary(text)
    ai_parsed = await parse_resume_with_ai(text)

    if ai_parsed:
        experience = ai_parsed.get('experience') or []
        role = 'Parsed Resume'
        if experience:
            first_exp = experience[0]
            if isinstance(first_exp, dict):
                role = first_exp.get('title') or first_exp.get('role') or 'Parsed Resume'
            elif isinstance(first_exp, str):
                role = first_exp

        # Compute dynamic match score based on parsed resume quality
        yoe = ai_parsed.get('years_of_experience') or 0.0
        try:
            yoe = float(yoe)
        except (ValueError, TypeError):
            yoe = 0.0

        # Clean/normalize education list to List[str]
        education_raw = ai_parsed.get('education')
        education_cleaned = []
        if isinstance(education_raw, list):
            for edu in education_raw:
                if isinstance(edu, dict):
                    parts = []
                    for k in ['degree', 'major', 'field_of_study', 'school', 'institution', 'university', 'year', 'date']:
                        v = edu.get(k) or edu.get(k.upper()) or edu.get(k.capitalize())
                        if v:
                            parts.append(str(v))
                    if not parts:
                        parts = [str(val) for val in edu.values() if val]
                    if parts:
                        education_cleaned.append(" - ".join(parts))
                elif isinstance(edu, str):
                    education_cleaned.append(edu)
                elif edu is not None:
                    education_cleaned.append(str(edu))
        elif isinstance(education_raw, str):
            education_cleaned = [education_raw]
        else:
            education_cleaned = None

        # Clean/normalize skills list to List[str]
        skills_raw = ai_parsed.get('skills')
        skills_cleaned = []
        if isinstance(skills_raw, list):
            for skill in skills_raw:
                if isinstance(skill, dict):
                    parts = [str(val) for val in skill.values() if val]
                    if parts:
                        skills_cleaned.append(" - ".join(parts))
                elif isinstance(skill, str):
                    skills_cleaned.append(skill)
                elif skill is not None:
                    skills_cleaned.append(str(skill))
        elif isinstance(skills_raw, str):
            skills_cleaned = [s.strip() for s in skills_raw.split(',') if s.strip()]

        if not skills_cleaned:
            skills_cleaned = ['Parsed', 'Resume']

        candidate_data = {
            'id': file_id,
            'name': ai_parsed.get('name') or 'Unknown Candidate',
            'role': role,
            'skills': skills_cleaned,
            'summary': ai_parsed.get('summary') or summary,
            'match_score': None,
            'reasoning': 'Resume ingested. Not yet scored against a search query.',
            'matched_nodes': ['Resume_Text', 'AI_Parsed_Skills'],
            'source_filename': source_filename,
            'stored_file': file_path,
            'created_at': now_iso(),
            'email': ai_parsed.get('email'),
            'education': education_cleaned,
            'years_of_experience': yoe,
        }
    else:
        candidate_data = {
            'id': file_id,
            'name': os.path.splitext(source_filename)[0].replace('_', ' ').replace('-', ' ').strip() or 'Unknown Candidate',
            'role': 'Parsed Resume',
            'skills': ['Parsed', 'Resume'],
            'summary': summary,
            'match_score': None,
            'reasoning': 'Resume ingested. Not yet scored against a search query.',
            'matched_nodes': ['Resume_Text', 'Parsed_Skills'],
            'source_filename': source_filename,
            'stored_file': file_path,
            'created_at': now_iso(),
        }

    candidate = CandidateNode(**candidate_data)
    MOCK_CANDIDATES.append(candidate)
    register_candidate(candidate_to_dict(candidate))

    # Defer Cognee memory extraction/indexing to background tasks so API returns instantly!
    background_tasks.add_task(store_candidate_memory, candidate_data, text)

    return UploadResponse(success=True, message='Resume uploaded successfully.', candidate=candidate)

@app.post('/search', response_model=SearchResponse)
async def search_candidates(request: SearchRequest):
    import re
    all_candidates = [CandidateNode(**cand) for cand in load_registered_candidates()]

    # 1. Try Cognee semantic search to get candidate IDs (with 1.5s timeout)
    cognee_ids = []
    try:
        cognee_results = await asyncio.wait_for(
            cognee_search_candidates(request.query),
            timeout=1.5
        )
        if cognee_results:
            for res in cognee_results:
                text = ""
                if hasattr(res, "text"):
                    text = res.text
                elif isinstance(res, dict) and "text" in res:
                    text = res["text"]
                elif isinstance(res, str):
                    text = res
                else:
                    text = str(res)
                for fid in re.findall(r"CANDIDATE_ID:\s*([a-f0-9\-]+)", text):
                    if fid not in cognee_ids:
                        cognee_ids.append(fid)
    except Exception as e:
        print(f"Cognee search timed out or failed: {e}")

    # 2. Resolve Cognee IDs + keyword fallback → collect unsorted candidates
    matched_ids = set()
    to_score = []  # list of CandidateNode that made it to results

    for cand_id in cognee_ids:
        for cand in all_candidates:
            if cand.id == cand_id:
                to_score.append(cand)
                matched_ids.add(cand.id)
                break

    query_lower = request.query.lower()
    for cand in all_candidates:
        if cand.id in matched_ids:
            continue
        if (
            query_lower in cand.summary.lower()
            or query_lower in cand.role.lower()
            or any(query_lower in skill.lower() for skill in cand.skills)
        ):
            to_score.append(cand)

    # 3. Score only the top 6 matching candidates in parallel (non-blocking)
    # This prevents rate-limit latency spikes and provides instant search results.
    to_score_limited = to_score[:6]
    to_score_remainder = to_score[6:]

    if to_score_limited:
        score_tasks = [
            _score_fn(
                query=request.query,
                name=cand.name,
                summary=cand.summary,
                skills=cand.skills,
            )
            for cand in to_score_limited
        ]
        scored_results = await asyncio.gather(*score_tasks, return_exceptions=True)

        for cand, scored in zip(to_score_limited, scored_results):
            if isinstance(scored, Exception):
                print(f"Scoring exception for {cand.name}: {scored}")
                cand.match_score = None
                cand.reasoning = "Automated scoring failed for this candidate."
            else:
                cand.match_score = scored["match_score"]
                cand.reasoning = scored["reasoning"]
                if scored.get("matched_nodes"):
                    cand.matched_nodes = scored["matched_nodes"]

    # Remainder candidates stay unscored initially to keep search instant
    for cand in to_score_remainder:
        cand.match_score = None
        cand.reasoning = "Candidate matches search keywords. Request full scoring to view analysis."

    # 4. Sort: highest score first, None last
    to_score.sort(key=lambda c: c.match_score if c.match_score is not None else -1, reverse=True)

    return SearchResponse(success=True, results=to_score)

@app.get('/candidates', response_model=SearchResponse)
async def list_candidates():
    candidates = [CandidateNode(**candidate) for candidate in load_registered_candidates()]
    return SearchResponse(success=True, results=candidates)

@app.post("/feedback")
async def feedback(request: FeedbackRequest):
    # 1. Update status in local candidates registry (Core Action)
    registry_updated = False
    try:
        candidates = load_registered_candidates()
        for cand in candidates:
            if cand.get("id") == request.candidate_id:
                cand["status"] = request.action
                register_candidate(cand)
                registry_updated = True
                break
    except Exception as e:
        print(f"Failed to update candidate registry: {e}")

    if not registry_updated:
        # If candidate wasn't found in registered list, check in our in-memory mock candidates list
        for cand in MOCK_CANDIDATES:
            if cand.id == request.candidate_id:
                cand.status = request.action
                break

    # 2. Log interaction to Cognee memory (Best Effort)
    cognee_success = True
    cognee_error = None
    try:
        await remember_interaction(
            candidate_id=request.candidate_id,
            action=request.action,
            recruiter_id=request.recruiter_id,
        )
    except Exception as exc:
        print(f"Cognee interaction logging failed (non-fatal): {exc}")
        cognee_success = False
        cognee_error = str(exc)

    return {
        "success": True,
        "message": f"Recorded '{request.action}' for candidate {request.candidate_id}.",
        "cognee_success": cognee_success,
        "cognee_error": cognee_error
    }
@app.post("/improve")
async def improve():
    try:
        await improve_memory()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return {
        "success": True,
        "message": "Cognee memory improved successfully.",
    }
@app.post("/forget")
async def forget():
    try:
        await delete_all_candidates()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return {
        "success": True,
        "message": "All candidate memories deleted successfully.",
    }

@app.post("/chat", response_model=ChatResponse)
async def chat_with_assistant(request: ChatRequest):
    try:
        from app.llm.client import ai
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"LLM client not available: {e}")

    # 1. Recall from Cognee memories
    cognee_context = ""
    try:
        cognee_results = await cognee_search_candidates(request.message)
        if cognee_results:
            contexts = []
            for res in cognee_results:
                text = ""
                if hasattr(res, "text"):
                    text = res.text
                elif isinstance(res, dict) and "text" in res:
                    text = res["text"]
                elif isinstance(res, str):
                    text = res
                else:
                    text = str(res)
                contexts.append(text)
            cognee_context = "\n---\n".join(contexts)
    except Exception as e:
        print(f"Cognee search failed in chat: {e}")

    # 2. Get registered candidates
    candidates = load_registered_candidates()
    candidates_context = json.dumps(candidates, indent=2)

    # 3. Formulate prompt for Gemini
    prompt = f"""
You are "RecruitAIr Assistant", a helpful, professional, and intelligent AI recruiter assistant.
You help recruitment teams analyze candidates, explain match reasoning, and surface candidate insights using memory and parsed resume details.

Here is the current candidate registry context:
{candidates_context}

Here are the recalled memories and timeline events from the Cognee Memory database matching the user query:
{cognee_context}

User Query:
"{request.message}"

Please answer the user's query clearly and concisely. Highlight candidate details, skills, or why they match where appropriate. 
If the user asks about a specific candidate, focus on them.
If you refer to memories or interactions (e.g., shortlisted, interviewed), state that they are from the team's shared hiring memory.
Keep your response concise, friendly, and professional (suitable for recruiters).
"""
    try:
        response = ai.generate(prompt)
        return ChatResponse(success=True, response=response)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gemini generation failed: {e}")