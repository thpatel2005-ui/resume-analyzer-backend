import os
from datetime import datetime
from functools import wraps

from flask import Flask, jsonify, request
from flask_cors import CORS
from flask_jwt_extended import JWTManager, create_access_token, get_jwt_identity, jwt_required
from pymongo import DESCENDING
from pymongo.errors import DuplicateKeyError
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from ai_engine import analyze_resume_text, extract_text, match_jobs
from config import Config
from database import db, init_db, oid, serialize_doc, serialize_docs

app = Flask(__name__)
app.config.from_object(Config)
os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
CORS(app, origins=Config.CORS_ORIGINS, supports_credentials=True)
JWTManager(app)
init_db()

ALLOWED_EXTENSIONS = {"pdf", "docx", "txt"}


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def current_user_id():
    return oid(get_jwt_identity())


def admin_required(fn):
    @wraps(fn)
    @jwt_required()
    def wrapper(*args, **kwargs):
        user = db.users.find_one({"_id": current_user_id()})
        if not user or user.get("role") != "admin":
            return jsonify({"message": "Admin access required"}), 403
        return fn(*args, **kwargs)
    return wrapper


def career_chat_reply(message):
    text = (message or "").lower()
    if "resume" in text or "ats" in text:
        return "\n".join([
            "Here is a resume improvement plan:",
            "1. Rewrite bullets with action verbs and measurable outcomes.",
            "2. Add role keywords from the job description.",
            "3. Keep your summary focused on one target role.",
            "4. Group technical skills by category.",
            "5. Add project impact such as users, speed, accuracy, revenue, or time saved.",
        ])
    if "interview" in text or "tell me about yourself" in text:
        return "\n".join([
            "Use this interview answer structure:",
            "1. Present: who you are and what you are focused on.",
            "2. Proof: one project or achievement that supports the role.",
            "3. Direction: why this opportunity fits your next step.",
            "",
            "Keep it under one minute and connect every sentence to the target job.",
        ])
    if "skill" in text or "learn" in text:
        return "\n".join([
            "A practical learning roadmap:",
            "1. Strengthen the core tools listed in your target job descriptions.",
            "2. Build one portfolio project that proves those skills.",
            "3. Add the project to your resume with measurable outcomes.",
            "4. Practice explaining tradeoffs, bugs, and decisions from the project.",
        ])
    if "job" in text or "apply" in text:
        return "\n".join([
            "For job matching, check four things before applying:",
            "1. Skills you already match.",
            "2. Missing skills you can learn quickly.",
            "3. Resume keywords that should be added.",
            "4. One project or result that proves role fit.",
            "",
            "You can apply when you match about 60-70% of the role and can explain the remaining gap.",
        ])
    return "\n".join([
        "I can help with that. Share your target role, experience level, and any resume or job description text.",
        "Then I can give you a more specific resume rewrite, interview answer, skill roadmap, or application plan.",
    ])


@app.get("/api/health")
def health():
    return jsonify({"status": "ok", "service": "CareerAI Hub API", "database": "MongoDB"})


@app.post("/api/auth/signup")
def signup():
    data = request.get_json()
    if data.get("password") != data.get("confirmPassword"):
        return jsonify({"message": "Passwords do not match"}), 400
    try:
        result = db.users.insert_one({
            "name": data["name"],
            "email": data["email"],
            "password": generate_password_hash(data["password"]),
            "role": "user",
            "created_at": datetime.utcnow(),
        })
    except DuplicateKeyError:
        return jsonify({"message": "Email already registered"}), 409
    user_id = str(result.inserted_id)
    token = create_access_token(identity=user_id)
    return jsonify({"token": token, "user": {"id": user_id, "name": data["name"], "email": data["email"], "role": "user"}})


@app.post("/api/auth/login")
def login():
    data = request.get_json()
    user = db.users.find_one({"email": data["email"]})
    if not user or not check_password_hash(user["password"], data["password"]):
        return jsonify({"message": "Invalid email or password"}), 401
    token = create_access_token(identity=str(user["_id"]))
    return jsonify({
        "token": token,
        "user": {"id": str(user["_id"]), "name": user["name"], "email": user["email"], "role": user["role"]},
    })


@app.post("/api/auth/forgot-password")
def forgot_password():
    return jsonify({"message": "Password reset instructions have been queued if the email exists."})


@app.post("/api/chat")
@jwt_required()
def career_chat():
    data = request.get_json(silent=True) or {}
    message = data.get("message", "").strip()
    if not message:
        return jsonify({"message": "Chat message is required"}), 400
    return jsonify({"reply": career_chat_reply(message)})


@app.get("/api/me")
@jwt_required()
def me():
    user = db.users.find_one({"_id": current_user_id()}, {"password": 0})
    return jsonify(serialize_doc(user))


@app.post("/api/resumes/analyze")
@jwt_required()
def analyze_resume():
    if "resume" not in request.files:
        return jsonify({"message": "Resume file is required"}), 400
    file = request.files["resume"]
    if not allowed_file(file.filename):
        return jsonify({"message": "Supported formats are PDF, DOCX, and TXT"}), 400
    filename = secure_filename(file.filename)
    path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
    file.save(path)
    text = extract_text(path)
    analysis = analyze_resume_text(text)
    result = db.resumes.insert_one({
        "user_id": current_user_id(),
        "resume_file": filename,
        "ats_score": analysis["atsScore"],
        "extracted_text": text,
        "created_at": datetime.utcnow(),
    })
    return jsonify({"resumeId": str(result.inserted_id), **analysis})


@app.get("/api/resumes/latest")
@jwt_required()
def latest_resume():
    resume = db.resumes.find_one({"user_id": current_user_id()}, sort=[("created_at", DESCENDING)])
    if not resume:
        return jsonify({"message": "No resume uploaded"}), 404
    return jsonify(serialize_doc(resume))


@app.get("/api/jobs")
@jwt_required()
def get_jobs():
    title = request.args.get("title", "")
    location = request.args.get("location", "")
    filters = {}
    if title:
        filters["title"] = {"$regex": title, "$options": "i"}
    if location:
        filters["location"] = {"$regex": location, "$options": "i"}
    jobs = db.jobs.find(filters).sort("created_at", DESCENDING)
    return jsonify(serialize_docs(jobs))


@app.get("/api/jobs/matches")
@jwt_required()
def get_matches():
    resume = db.resumes.find_one({"user_id": current_user_id()}, sort=[("created_at", DESCENDING)])
    jobs = serialize_docs(db.jobs.find().sort("created_at", DESCENDING))
    resume_text = resume["extracted_text"] if resume else "Python React SQL Flask machine learning data analysis communication"
    return jsonify(match_jobs(resume_text, jobs))


@app.get("/api/news")
def get_news():
    category = request.args.get("category")
    search = request.args.get("search", "")
    filters = {}
    if category and category != "All":
        filters["category"] = category
    if search:
        filters["title"] = {"$regex": search, "$options": "i"}
    rows = db.news.find(filters).sort("published_at", DESCENDING)
    return jsonify(serialize_docs(rows))


@app.get("/api/news/<news_id>")
def news_detail(news_id):
    row = db.news.find_one({"_id": oid(news_id)})
    return jsonify(serialize_doc(row)) if row else (jsonify({"message": "News not found"}), 404)


@app.get("/api/dashboard")
@jwt_required()
def dashboard():
    resume = db.resumes.find_one({"user_id": current_user_id()}, sort=[("created_at", DESCENDING)])
    return jsonify({
        "atsScore": resume["ats_score"] if resume else 78,
        "totalApplications": 14,
        "recommendedJobs": db.jobs.count_documents({}),
        "newsFeed": serialize_docs(db.news.find().sort("published_at", DESCENDING).limit(4)),
        "skillTracker": [
            {"skill": "Python", "progress": 86},
            {"skill": "React", "progress": 74},
            {"skill": "System Design", "progress": 58},
        ],
    })


@app.get("/api/assistant/interview")
@jwt_required()
def interview_questions():
    role = request.args.get("role", "Software Developer")
    return jsonify({
        "hr": ["Tell me about yourself.", "Describe a challenging project.", "Why should we hire you?"],
        "technical": [f"What core skills are required for a {role}?", "Explain a project architecture you built.", "How do you debug production issues?"],
        "careerRoadmap": ["Strengthen fundamentals", "Build two portfolio projects", "Earn one role-relevant certification", "Practice mock interviews"],
    })


@app.get("/api/admin/analytics")
@admin_required
def admin_analytics():
    return jsonify({
        "totalUsers": db.users.count_documents({}),
        "resumesUploaded": db.resumes.count_documents({}),
        "jobsPosted": db.jobs.count_documents({}),
        "newsArticles": db.news.count_documents({}),
    })


@app.route("/api/admin/<resource>", methods=["GET", "POST"])
@admin_required
def admin_collection(resource):
    if resource not in {"users", "jobs", "news"}:
        return jsonify({"message": "Invalid resource"}), 404
    collection = db[resource]
    if request.method == "GET":
        projection = {"password": 0} if resource == "users" else None
        return jsonify(serialize_docs(collection.find({}, projection).sort("_id", DESCENDING)))
    data = request.get_json()
    created_at = datetime.utcnow()
    if resource == "jobs":
        collection.insert_one({
            "title": data["title"],
            "company": data["company"],
            "location": data["location"],
            "salary": data.get("salary", ""),
            "experience": data.get("experience", "Entry"),
            "skills_required": data["skills_required"],
            "description": data.get("description", ""),
            "created_at": created_at,
        })
    elif resource == "news":
        collection.insert_one({
            "title": data["title"],
            "category": data["category"],
            "source": data.get("source", "CareerAI Business"),
            "content": data["content"],
            "image": data.get("image", ""),
            "published_at": created_at,
        })
    return jsonify({"message": "Created"})


@app.route("/api/admin/<resource>/<item_id>", methods=["PUT", "DELETE"])
@admin_required
def admin_item(resource, item_id):
    if resource not in {"users", "jobs", "news"}:
        return jsonify({"message": "Invalid resource"}), 404
    collection = db[resource]
    if request.method == "DELETE":
        collection.delete_one({"_id": oid(item_id)})
        return jsonify({"message": "Deleted"})
    data = request.get_json()
    if resource == "jobs":
        update = {
            "title": data["title"],
            "company": data["company"],
            "location": data["location"],
            "salary": data.get("salary", ""),
            "experience": data.get("experience", "Entry"),
            "skills_required": data["skills_required"],
            "description": data.get("description", ""),
        }
    elif resource == "news":
        update = {
            "title": data["title"],
            "category": data["category"],
            "source": data.get("source", "CareerAI Business"),
            "content": data["content"],
            "image": data.get("image", ""),
        }
    else:
        update = {"name": data.get("name"), "email": data.get("email"), "role": data.get("role", "user")}
    collection.update_one({"_id": oid(item_id)}, {"$set": update})
    return jsonify({"message": "Updated"})


if __name__ == "__main__":
    app.run(debug=True)
