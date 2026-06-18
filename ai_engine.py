import re
from collections import Counter
from pathlib import Path

from docx import Document
from PyPDF2 import PdfReader
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

SKILL_BANK = {
    "python", "java", "javascript", "react", "node", "flask", "django", "sql",
    "mysql", "mongodb", "aws", "azure", "docker", "kubernetes", "git", "html",
    "css", "tailwind", "machine learning", "nlp", "data analysis", "excel",
    "tensorflow", "pytorch", "scikit-learn", "communication", "leadership",
    "problem solving", "project management", "rest api", "linux", "tableau"
}

ACTION_VERBS = {
    "built", "designed", "developed", "implemented", "optimized", "led", "created",
    "launched", "improved", "automated", "integrated", "deployed", "analyzed"
}


def extract_text(file_path):
    path = Path(file_path)
    if path.suffix.lower() == ".pdf":
        reader = PdfReader(str(path))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    if path.suffix.lower() == ".docx":
        document = Document(str(path))
        return "\n".join(paragraph.text for paragraph in document.paragraphs)
    return path.read_text(encoding="utf-8", errors="ignore")


def extract_profile(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    email = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text)
    phone = re.search(r"(\+?\d[\d\s().-]{8,}\d)", text)
    skills = sorted(skill for skill in SKILL_BANK if skill in text.lower())
    return {
        "name": lines[0] if lines else "Candidate",
        "email": email.group(0) if email else "",
        "phone": phone.group(0) if phone else "",
        "skills": skills,
        "education": section_excerpt(text, ["education", "degree", "university", "college"]),
        "experience": section_excerpt(text, ["experience", "work", "internship", "employment"]),
        "projects": section_excerpt(text, ["project", "portfolio", "github"]),
        "certifications": section_excerpt(text, ["certification", "certificate", "licensed"]),
    }


def section_excerpt(text, keywords):
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
    selected = [s.strip() for s in sentences if any(k in s.lower() for k in keywords)]
    return selected[:5]


def analyze_resume_text(text):
    profile = extract_profile(text)
    word_count = len(re.findall(r"\w+", text))
    skill_score = min(len(profile["skills"]) * 7, 35)
    keyword_score = 20 if any(k in text.lower() for k in ["impact", "metrics", "revenue", "performance", "users"]) else 10
    action_count = sum(1 for verb in ACTION_VERBS if re.search(rf"\b{verb}\b", text.lower()))
    action_score = min(action_count * 4, 20)
    format_score = 15 if word_count > 250 else 8
    contact_score = 10 if profile["email"] and profile["phone"] else 4
    ats_score = min(skill_score + keyword_score + action_score + format_score + contact_score, 100)
    missing_skills = sorted(list(SKILL_BANK - set(profile["skills"])))[:8]
    weak_keywords = [] if keyword_score == 20 else ["impact", "metrics", "scale", "performance", "business value"]
    formatting = [] if word_count > 250 else ["Resume appears short; add measurable project and experience details."]
    if not profile["email"] or not profile["phone"]:
        formatting.append("Add clear contact details near the top.")
    suggestions = [
        "Quantify achievements with numbers, scope, and outcomes.",
        "Add role-specific keywords from target job descriptions.",
        "Start bullet points with strong action verbs.",
        "Group technical skills by category for faster ATS parsing.",
    ]
    return {
        "profile": profile,
        "atsScore": ats_score,
        "missingSkills": missing_skills,
        "formattingIssues": formatting,
        "weakKeywords": weak_keywords,
        "grammarSuggestions": ["Keep bullet points concise and use consistent tense."],
        "actionVerbUsage": {"count": action_count, "status": "Strong" if action_count >= 5 else "Needs improvement"},
        "recommendations": suggestions,
        "skillDistribution": Counter(skill.split()[0] for skill in profile["skills"]),
        "experienceLevel": infer_experience_level(text),
    }


def infer_experience_level(text):
    years = [int(value) for value in re.findall(r"(\d+)\+?\s+years?", text.lower())]
    max_years = max(years) if years else 0
    if max_years >= 6:
        return "Senior"
    if max_years >= 2:
        return "Mid-Level"
    return "Entry-Level"


def match_jobs(resume_text, jobs):
    documents = [resume_text] + [
        f"{job['title']} {job['company']} {job['skills_required']} {job.get('description', '')}"
        for job in jobs
    ]
    vectorizer = TfidfVectorizer(stop_words="english")
    matrix = vectorizer.fit_transform(documents)
    similarities = cosine_similarity(matrix[0:1], matrix[1:]).flatten()
    resume_skills = set(extract_profile(resume_text)["skills"])
    results = []
    for job, similarity in zip(jobs, similarities):
        required = {skill.strip().lower() for skill in job["skills_required"].split(",") if skill.strip()}
        overlap = resume_skills.intersection(required)
        skill_score = int((len(overlap) / max(len(required), 1)) * 100)
        experience_score = 82 if job.get("experience", "Entry").lower() in resume_text.lower() else 64
        match_score = int((similarity * 55) + (skill_score * 0.35) + (experience_score * 0.10))
        results.append({
            **job,
            "matchScore": min(match_score, 100),
            "skillMatchScore": skill_score,
            "experienceMatchScore": experience_score,
            "requiredSkills": sorted(required),
            "missingSkills": sorted(required - resume_skills),
            "learningRecommendations": [f"Build a portfolio project using {skill}." for skill in sorted(required - resume_skills)[:3]],
        })
    return sorted(results, key=lambda item: item["matchScore"], reverse=True)
