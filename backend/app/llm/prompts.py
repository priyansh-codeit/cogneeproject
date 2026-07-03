def resume_prompt(resume_text: str) -> str:
    return f"""
You are an expert ATS resume parser.

Extract ALL useful information from the following resume.

Return ONLY valid JSON.

Use this structure:

{{
    "name": "",
    "email": "",
    "phone": "",
    "linkedin": "",
    "github": "",
    "location": "",

    "summary": "",

    "skills": [],

    "education": [],

    "experience": [],

    "projects": [],

    "certifications": [],

    "achievements": [],

    "languages": [],

    "years_of_experience": 0
}}

Resume:

{resume_text}
"""


def match_prompt(query: str, candidate_name: str, candidate_summary: str, candidate_skills: list) -> str:
    skills_str = ", ".join(candidate_skills) if candidate_skills else "none listed"
    return f"""You are a recruiting assistant scoring how well a candidate fits a recruiter's search query.

Recruiter query: "{query}"

Candidate: {candidate_name}
Skills: {skills_str}
Summary: {candidate_summary}

Score this candidate's fit for the query on a 0-100 scale:
- 90-100: exceptional, direct match on core requirements
- 70-89: strong match, meets most requirements
- 40-69: partial match, some relevant overlap
- 0-39: weak or no relevant match

Respond ONLY with valid JSON, no markdown fences, in this exact shape:
{{
  "match_score": <integer 0-100>,
  "reasoning": "<one or two sentence explanation citing specific skills or experience from the candidate>",
  "matched_nodes": ["<relevant skill or keyword>", "<relevant skill or keyword>"]
}}"""