import os
import uuid
import json
from fastapi import FastAPI, UploadFile, File, HTTPException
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
async def upload_resume(file: UploadFile = File(...)):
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
    ai_parsed = parse_resume_with_ai(text)

    if ai_parsed:
        experience = ai_parsed.get('experience') or []
        role = experience[0].get('title', 'Parsed Resume') if experience else 'Parsed Resume'

        # Compute dynamic match score based on parsed resume quality
        yoe = ai_parsed.get('years_of_experience') or 0.0
        try:
            yoe = float(yoe)
        except (ValueError, TypeError):
            yoe = 0.0

        candidate_data = {
            'id': file_id,
            'name': ai_parsed.get('name') or 'Unknown Candidate',
            'role': role,
            'skills': ai_parsed.get('skills') or ['Parsed', 'Resume'],
            'summary': ai_parsed.get('summary') or summary,
            'match_score': None,
            'reasoning': 'Resume ingested. Not yet scored against a search query.',
            'matched_nodes': ['Resume_Text', 'AI_Parsed_Skills'],
            'source_filename': source_filename,
            'stored_file': file_path,
            'created_at': now_iso(),
            'email': ai_parsed.get('email'),
            'education': ai_parsed.get('education'),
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

    memory_saved = await store_candidate_memory(candidate_data, text)
    if not memory_saved:
        candidate.reasoning += ' Cognee storage failed or is not configured.'
        register_candidate(candidate_to_dict(candidate))

    return UploadResponse(success=True, message='Resume uploaded successfully.', candidate=candidate)

@app.post('/search', response_model=SearchResponse)
async def search_candidates(request: SearchRequest):
    from app.llm.scoring import score_candidate_against_query
    all_candidates = [CandidateNode(**cand) for cand in load_registered_candidates()]
    results = []

    # 1. Try Cognee search
    cognee_ids = []
    try:
        cognee_results = await cognee_search_candidates(request.query)
        if cognee_results:
            import re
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

                found_ids = re.findall(r"CANDIDATE_ID:\s*([a-f0-9\-]+)", text)
                for fid in found_ids:
                    if fid not in cognee_ids:
                        cognee_ids.append(fid)
    except Exception as e:
        print(f"Cognee search failed: {e}")

    # 2. Map Cognee IDs back to actual candidates and score with LLM
    matched_ids = set()
    for cand_id in cognee_ids:
        for cand in all_candidates:
            if cand.id == cand_id:
                scored = score_candidate_against_query(
                    query=request.query,
                    name=cand.name,
                    summary=cand.summary,
                    skills=cand.skills,
                )
                cand.match_score = scored["match_score"]
                cand.reasoning = scored["reasoning"]
                if scored["matched_nodes"]:
                    cand.matched_nodes = scored["matched_nodes"]
                results.append(cand)
                matched_ids.add(cand.id)
                break

    # 3. Fallback: keyword match remaining candidates, then score with LLM
    query = request.query.lower()
    for cand in all_candidates:
        if cand.id in matched_ids:
            continue
        if (
            query in cand.summary.lower()
            or query in cand.role.lower()
            or any(query in skill.lower() for skill in cand.skills)
        ):
            scored = score_candidate_against_query(
                query=request.query,
                name=cand.name,
                summary=cand.summary,
                skills=cand.skills,
            )
            cand.match_score = scored["match_score"]
            cand.reasoning = scored["reasoning"]
            if scored["matched_nodes"]:
                cand.matched_nodes = scored["matched_nodes"]
            results.append(cand)

    # Sort: highest match_score first, None scores go last
    results.sort(key=lambda c: c.match_score if c.match_score is not None else -1, reverse=True)

    return SearchResponse(success=True, results=results)

@app.get('/candidates', response_model=SearchResponse)
async def list_candidates():
    candidates = [CandidateNode(**candidate) for candidate in load_registered_candidates()]
    return SearchResponse(success=True, results=candidates)

@app.post("/feedback")
async def feedback(request: FeedbackRequest):
    try:
        await remember_interaction(
            candidate_id=request.candidate_id,
            action=request.action,
            recruiter_id=request.recruiter_id,
        )

        # Load and update in candidates registry
        candidates = load_registered_candidates()
        for cand in candidates:
            if cand.get("id") == request.candidate_id:
                cand["status"] = request.action
                register_candidate(cand)
                break
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "success": True,
        "message": f"Recorded '{action}' for candidate {candidate_id}",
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