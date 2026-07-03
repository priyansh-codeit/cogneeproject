import os
import uuid
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from app.cognee.interaction import remember_interaction
from app.cognee.recall import search_candidates as cognee_search_candidates
from app.cognee.improve import improve_memory
from app.cognee.forget import delete_all_candidates
from .schemas import UploadResponse, SearchRequest, SearchResponse, CandidateNode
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

        candidate_data = {
            'id': file_id,
            'name': ai_parsed.get('name') or 'Unknown Candidate',
            'role': role,
            'skills': ai_parsed.get('skills') or ['Parsed', 'Resume'],
            'summary': ai_parsed.get('summary') or summary,
            'match_score': 75,
            'reasoning': 'Parsed with AI resume extraction.',
            'matched_nodes': ['Resume_Text', 'AI_Parsed_Skills'],
            'source_filename': source_filename,
            'stored_file': file_path,
            'created_at': now_iso(),
            'email': ai_parsed.get('email'),
            'education': ai_parsed.get('education'),
            'years_of_experience': ai_parsed.get('years_of_experience'),
        }
    else:
        candidate_data = {
            'id': file_id,
            'name': os.path.splitext(source_filename)[0].replace('_', ' ').replace('-', ' ').strip() or 'Unknown Candidate',
            'role': 'Parsed Resume',
            'skills': ['Parsed', 'Resume'],
            'summary': summary,
            'match_score': 75,
            'reasoning': 'Extracted resume text and stored candidate context. AI parsing unavailable, used fallback.',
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
    try:
        cognee_results = await cognee_search_candidates(request.query)

        # For now, return Cognee's raw results if available.
        # We'll map them to CandidateNode objects later.
        if cognee_results:
            formatted_results = []

            for i, result in enumerate(cognee_results):
                formatted_results.append(
                CandidateNode(
                    id=f"cognee-{i}",
                    name="Cognee Match",
                    role="Retrieved Memory",
                    skills=[],
                    summary=result.text,
                    match_score=100,
                    reasoning="Retrieved from Cognee memory.",
                    matched_nodes=[result.source],
                )
            )

            return SearchResponse(
            success=True,
            results=formatted_results,
        )
    except Exception as e:
        print(f"Cognee search failed: {e}")

    # Fallback to existing mock search
    query = request.query.lower()
    results = []

    for candidate in MOCK_CANDIDATES:
        if (
            query in candidate.summary.lower()
            or query in candidate.role.lower()
            or any(query in skill.lower() for skill in candidate.skills)
        ):
            results.append(candidate)

    return SearchResponse(success=True, results=results)

@app.get('/candidates', response_model=SearchResponse)
async def list_candidates():
    candidates = [CandidateNode(**candidate) for candidate in load_registered_candidates()]
    return SearchResponse(success=True, results=candidates)

@app.post("/feedback")
async def feedback(
    candidate_id: str,
    action: str,
    recruiter_id: str = "default",
):
    try:
        await remember_interaction(
            candidate_id=candidate_id,
            action=action,
            recruiter_id=recruiter_id,
        )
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