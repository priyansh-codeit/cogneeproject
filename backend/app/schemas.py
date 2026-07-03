from pydantic import BaseModel
from typing import List, Optional

class CandidateNode(BaseModel):
    id: str
    name: str
    role: str
    skills: List[str]
    summary: str
    match_score: Optional[int] = None
    reasoning: str
    matched_nodes: List[str]
    source_filename: Optional[str] = None
    stored_file: Optional[str] = None
    created_at: Optional[str] = None
    email: Optional[str] = None
    education: Optional[List[str]] = None
    years_of_experience: Optional[float] = None
    status: Optional[str] = None

class UploadResponse(BaseModel):
    success: bool
    message: str
    candidate: Optional[CandidateNode] = None

class SearchRequest(BaseModel):
    query: str

class SearchResponse(BaseModel):
    success: bool
    results: List[CandidateNode]

class ChatRequest(BaseModel):
    message: str
    candidate_id: Optional[str] = None

class ChatResponse(BaseModel):
    success: bool
    response: str

class FeedbackRequest(BaseModel):
    candidate_id: str
    action: str
    recruiter_id: str = "default"