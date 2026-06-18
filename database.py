from datetime import datetime

from bson import ObjectId
from pymongo import ASCENDING, MongoClient
from pymongo.errors import DuplicateKeyError
from werkzeug.security import generate_password_hash

from config import Config

client = MongoClient(Config.MONGO_URI)
db = client[Config.MONGO_DB_NAME]


def serialize_doc(doc):
    if not doc:
        return None
    clean = {}
    for key, value in doc.items():
        if key == "_id":
            clean["id"] = str(value)
        elif isinstance(value, ObjectId):
            clean[key] = str(value)
        elif isinstance(value, datetime):
            clean[key] = value.isoformat()
        else:
            clean[key] = value
    return clean


def serialize_docs(docs):
    return [serialize_doc(doc) for doc in docs]


def oid(value):
    return ObjectId(value)


def init_db():
    db.users.create_index([("email", ASCENDING)], unique=True)
    db.resumes.create_index([("user_id", ASCENDING), ("created_at", ASCENDING)])
    db.jobs.create_index([("title", ASCENDING), ("location", ASCENDING)])
    db.news.create_index([("category", ASCENDING), ("published_at", ASCENDING)])
    db.job_matches.create_index([("user_id", ASCENDING), ("job_id", ASCENDING)])

    try:
        db.users.insert_one({
            "name": "CareerAI Admin",
            "email": "admin@careerai.test",
            "password": generate_password_hash("Admin@123"),
            "role": "admin",
            "created_at": datetime.utcnow(),
        })
    except DuplicateKeyError:
        pass

    if db.jobs.count_documents({}) == 0:
        db.jobs.insert_many([
            {
                "title": "AI/ML Engineer",
                "company": "NexaWorks",
                "location": "Bengaluru, India",
                "salary": "INR 12L - INR 22L",
                "experience": "Mid-Level",
                "skills_required": "python,machine learning,nlp,scikit-learn,sql,aws",
                "description": "Build NLP ranking models and production ML APIs.",
                "created_at": datetime.utcnow(),
            },
            {
                "title": "Frontend React Developer",
                "company": "BlueGrid Labs",
                "location": "Remote",
                "salary": "INR 8L - INR 16L",
                "experience": "Entry-Level",
                "skills_required": "javascript,react,html,css,tailwind,git",
                "description": "Create responsive SaaS dashboards and data-rich interfaces.",
                "created_at": datetime.utcnow(),
            },
            {
                "title": "Data Analyst",
                "company": "FinSight Analytics",
                "location": "Mumbai, India",
                "salary": "INR 7L - INR 14L",
                "experience": "Entry-Level",
                "skills_required": "sql,python,excel,data analysis,tableau,communication",
                "description": "Analyze business metrics and prepare executive dashboards.",
                "created_at": datetime.utcnow(),
            },
            {
                "title": "Full Stack Developer",
                "company": "CloudHire",
                "location": "Hyderabad, India",
                "salary": "INR 10L - INR 20L",
                "experience": "Mid-Level",
                "skills_required": "react,flask,python,mongodb,rest api,docker",
                "description": "Develop secure web applications and REST APIs.",
                "created_at": datetime.utcnow(),
            },
        ])

    if db.news.count_documents({}) == 0:
        db.news.insert_many([
            {
                "title": "Markets Rise as Technology Stocks Lead Fresh Rally",
                "category": "Stock Market",
                "source": "Business Daily",
                "content": "Technology shares led a broad market rally as investors responded to stronger earnings guidance and renewed confidence in AI infrastructure spending.",
                "image": "https://images.unsplash.com/photo-1642790106117-e829e14a795f?auto=format&fit=crop&w=900&q=80",
                "published_at": datetime.utcnow(),
            },
            {
                "title": "Startups Increase Hiring for Applied AI Roles",
                "category": "Startups",
                "source": "Venture Pulse",
                "content": "Early-stage companies are prioritizing engineers who can ship practical AI features, evaluate models, and connect machine learning systems to customer workflows.",
                "image": "https://images.unsplash.com/photo-1559136555-9303baea8ebd?auto=format&fit=crop&w=900&q=80",
                "published_at": datetime.utcnow(),
            },
            {
                "title": "Cloud Spending Remains Strong Across Enterprises",
                "category": "Technology",
                "source": "Tech Ledger",
                "content": "Enterprise cloud budgets continue to expand as companies modernize internal platforms and invest in analytics, automation, and cybersecurity.",
                "image": "https://images.unsplash.com/photo-1451187580459-43490279c0fa?auto=format&fit=crop&w=900&q=80",
                "published_at": datetime.utcnow(),
            },
            {
                "title": "AI Tools Become Core to Finance Team Workflows",
                "category": "Finance",
                "source": "Finance Brief",
                "content": "Finance teams are adopting AI assistants for forecasting, report review, compliance checks, and faster decision support.",
                "image": "https://images.unsplash.com/photo-1554224155-6726b3ff858f?auto=format&fit=crop&w=900&q=80",
                "published_at": datetime.utcnow(),
            },
        ])
