"""ML categoriser (TF-IDF + logistic regression, scikit-learn).

Used for: (1) automatic time-entry tagging from app/window titles, (2) auto-tagging task descriptions.
It starts from a built-in labelled seed set and is retrained on real, user-corrected entries
(continuous improvement loop: POST /api/admin/retrain-models).
"""
from __future__ import annotations

import re
import threading

import joblib
import os
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline

from ..config import settings

PRODUCTIVE = {"Development", "Design", "Documentation", "Meetings", "Communication", "Planning",
              "Research", "Learning", "Data & Analytics", "Admin", "Other"}
NON_PRODUCTIVE = {"Social Media", "Entertainment", "Break"}
CATEGORIES = sorted(PRODUCTIVE | NON_PRODUCTIVE)

SEED = {
    "Development": ["visual studio code main.py", "vscode backend api routes", "github pull request review", "pycharm debugging session",
                    "terminal npm run build", "fix bug in login module", "implement rest api endpoint", "write unit tests pytest",
                    "git commit and push", "docker compose deploy", "intellij idea java spring boot", "stack trace exception debugging",
                    "code review refactor class", "sql database migration", "react component development", "python script automation", "deploy to server ci pipeline",
                    "develop feature backend", "coding the module", "programming assignment"],
    "Design": ["figma wireframe mockup", "photoshop banner design", "design ui screens", "logo design illustrator", "canva poster design",
               "prototype user interface", "sketch app layout", "design system colors typography", "ux research wireframes", "create mockups for dashboard"],
    "Documentation": ["write documentation readme", "confluence page update", "microsoft word report draft", "google docs specification", "technical writing guide",
                      "prepare project report", "update wiki notes", "write user manual", "draft proposal document", "documenting api"],
    "Meetings": ["zoom meeting", "google meet call", "microsoft teams meeting", "daily standup sync", "client call discussion", "one on one with manager",
                 "sprint retrospective meeting", "interview panel discussion", "webex conference", "team sync call", "project review meeting"],
    "Communication": ["gmail inbox reply emails", "outlook mail", "slack messages channel", "reply to client email", "discord team chat",
                      "answer messages", "send status update email", "whatsapp web work group", "telegram team", "email follow up"],
    "Planning": ["jira board backlog", "trello board planning", "sprint planning", "roadmap prioritization", "plan the week tasks", "asana project timeline",
                 "notion planning page", "create task breakdown", "estimate stories", "organise todo list"],
    "Research": ["google search how to", "stack overflow question", "read research paper arxiv", "wikipedia article", "investigate library options",
                 "compare tools research", "reading documentation to evaluate", "medium article technology", "market research competitors", "explore new framework"],
    "Learning": ["coursera course lecture", "udemy tutorial video", "youtube tutorial machine learning", "study for exam", "kaggle course",
                 "online class lecture notes", "learn react course", "freecodecamp lesson", "edx module", "practice leetcode problems", "read book chapter to learn"],
    "Data & Analytics": ["excel spreadsheet analysis", "jupyter notebook pandas", "power bi dashboard", "tableau visualization", "sql query analytics",
                         "google sheets report numbers", "data cleaning csv", "train machine learning model", "matplotlib charts", "analyse metrics kpi"],
    "Admin": ["timesheet submission", "expense report", "hr portal leave request", "invoice processing", "filing paperwork", "update crm records",
              "book travel tickets for work", "office admin tasks", "compliance form", "purchase order approval"],
    "Social Media": ["facebook feed", "instagram reels", "twitter timeline", "reddit front page", "tiktok", "linkedin feed scrolling", "snapchat", "pinterest browsing",
                     "x.com trending", "scrolling social media", "facebook messenger memes"],
    "Entertainment": ["youtube music video", "netflix series", "spotify playlist", "steam game", "prime video movie", "hotstar cricket match", "twitch stream",
                      "playing games", "watching movie", "funny videos compilation", "gaming valorant"],
    "Break": ["lunch break", "coffee break", "idle away from keyboard", "screen locked", "walk outside", "tea break", "rest", "snack", "stretch break", "afk"],
}

MORE = {
    "Development": ["debugging null pointer in service", "merge request approved", "npm install dependencies", "unit tests failing on ci", "write sql stored procedure", "setting up kubernetes manifests", "implement oauth login flow",
                    "optimise api response time", "android studio emulator build", "postman api testing", "fix css layout bug", "code refactoring session"],
    "Design": ["adobe xd prototype", "create icon set", "colour palette exploration", "poster layout in canva", "user flow diagram", "brand guideline update", "usability testing mockups", "illustration for blog"],
    "Documentation": ["writing project proposal", "meeting minutes notes", "update knowledge base article", "api reference page", "technical design document", "training material draft", "write test plan document", "proofreading the report"],
    "Meetings": ["quarterly business review call", "weekly one to one", "product demo to stakeholders", "retro meeting with team", "conference call with vendor", "all hands meeting", "kickoff meeting for project", "video call with customer"],
    "Communication": ["answering customer emails", "team channel discussion", "slack huddle thread", "drafting an email to manager", "responding to support tickets", "linkedin message to recruiter about work", "mail merge newsletter", "checking inbox"],
    "Planning": ["prioritising next quarter goals", "kanban board grooming", "capacity planning spreadsheet", "release planning", "define milestones", "weekly planning session", "backlog refinement", "set okr targets"],
    "Research": ["reading blog posts on architecture", "benchmark comparison of databases", "looking up error message online", "evaluate vendors proposals", "literature review", "browsing documentation to understand api", "competitor analysis", "feasibility study"],
    "Learning": ["watching lecture on algorithms", "practice coding challenges", "attending webinar to upskill", "reading book chapter on design patterns", "online certification preparation", "taking notes from course video", "revision for exam", "workshop on cloud basics"],
    "Data & Analytics": ["building pivot tables", "exploratory data analysis", "writing sql to count users", "model evaluation notebook", "dashboard refresh in looker", "cleaning dataset with pandas", "ab test results analysis", "report metrics in sheets"],
    "Admin": ["approving leave requests", "reconcile expenses", "vendor onboarding forms", "update employee records", "scheduling office supplies order", "submit reimbursement claim", "renew software licences", "tax documents filing"],
    "Social Media": ["scrolling instagram stories", "checking twitter notifications", "reddit thread browsing", "facebook groups", "watching tiktok videos", "browsing memes on 9gag", "snapchat chats", "pinterest boards for fun"],
    "Entertainment": ["watching netflix episode", "listening to spotify podcast", "playing steam games", "streaming cricket highlights", "youtube gaming videos", "watching a movie trailer", "playing mobile game", "twitch streamer watching"],
    "Break": ["quick coffee chat in pantry", "stepping away from desk", "lunch with colleagues", "short walk", "afternoon tea", "screen saver idle", "stretching exercises", "phone call personal"],
}
for _c, _items in MORE.items():
    SEED[_c] += _items

# known apps / sites / file types -> category (a transparent knowledge layer in front of the ML model)
HINTS = {
    "Development": ["vscode", "visual studio", "pycharm", "intellij", "webstorm", "android studio", "xcode", "eclipse", "sublime", "github", "gitlab", "bitbucket", "terminal", "powershell", "docker", "postman", "pytest",
                    "jenkins", "kubernetes", "stack trace", "localhost", r"\.py", r"\.js", r"\.ts", r"\.java", r"\.cpp", r"\.go", r"\.rs"],
    "Design": ["figma", "photoshop", "illustrator", "canva", "sketch", "adobe xd", "zeplin", "lightroom", "blender"],
    "Documentation": ["confluence", "microsoft word", "winword", "google docs", "readme", "wiki", r"\.docx", "markdown"],
    "Meetings": ["zoom", "google meet", "meet.google", "microsoft teams", "teams meeting", "webex", "gotomeeting", "stand-up", "standup", "one on one", "1:1"],
    "Communication": ["gmail", "outlook", "slack", "discord", "telegram", "whatsapp", "thunderbird", "inbox", "skype"],
    "Planning": ["jira", "trello", "asana", "clickup", "monday.com", "linear", "miro", "roadmap", "backlog", "sprint planning"],
    "Research": ["stack overflow", "stackoverflow", "arxiv", "wikipedia", "google scholar", "quora", "google search"],
    "Learning": ["coursera", "udemy", "edx", "khan academy", "freecodecamp", "pluralsight", "leetcode", "hackerrank", "nptel", "lecture", "tutorial"],
    "Data & Analytics": ["excel", "jupyter", "power bi", "powerbi", "tableau", "google sheets", "colab", "pgadmin", "grafana", "metabase", "looker", r"\.ipynb", r"\.csv", r"\.xlsx"],
    "Admin": ["timesheet", "expense", "invoice", "payroll", "hr portal", "reimbursement", "workday"],
    "Social Media": ["facebook", "instagram", "twitter", r"x\.com", "reddit", "tiktok", "snapchat", "pinterest", "9gag"],
    "Entertainment": ["netflix", "spotify", "prime video", "hotstar", "disney", "twitch", "steam", "youtube music", "gaming", "valorant", "minecraft", "sonyliv", "zee5"],
    "Break": ["lunch", "coffee", "idle", "screen locked", "afk", "tea break"],
}
def _compile_hints(keys: list[str]) -> re.Pattern:
    exts = [k for k in keys if k.startswith("\\.")]  # file extensions: may directly follow a file name
    words = [re.escape(k) if not k.startswith(("\\.", "x\\.")) else k for k in keys if k not in exts]
    parts = []
    if words:
        parts.append(r"(?<![a-z0-9])(?:" + "|".join(words) + r")(?![a-z0-9])")
    if exts:
        parts.append(r"(?:" + "|".join(exts) + r")(?![a-z0-9])")
    return re.compile("|".join(parts), re.I)


_HINT_RX = {c: _compile_hints(ks) for c, ks in HINTS.items()}


def hint_category(text: str) -> str | None:
    """Return a category only when the text clearly names a known app/site/file type of exactly one category."""
    hits = {c: len(rx.findall(text)) for c, rx in _HINT_RX.items()}
    hits = {c: n for c, n in hits.items() if n}
    return next(iter(hits)) if len(hits) == 1 else None


_lock = threading.Lock()
_model: Pipeline | None = None


def _build() -> Pipeline:
    feats = FeatureUnion([
        ("word", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, lowercase=True)),
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, lowercase=True)),
    ])
    return Pipeline([("tfidf", feats), ("clf", LogisticRegression(C=12, max_iter=500))])


def train(extra: list[tuple[str, str]] | None = None) -> Pipeline:
    texts, labels = [], []
    for cat, items in SEED.items():
        texts += items
        labels += [cat] * len(items)
    for t, c in (extra or []):
        if t and c in CATEGORIES:
            texts.append(t)
            labels.append(c)
    model = _build()
    model.fit(texts, labels)
    return model


def get_model() -> Pipeline:
    global _model
    with _lock:
        if _model is None:
            path = os.path.join(settings.model_dir, "categorizer.joblib")
            if os.path.exists(path):
                try:
                    _model = joblib.load(path)
                except Exception:
                    _model = None
            if _model is None:
                _model = train()
        return _model


def retrain(extra: list[tuple[str, str]]) -> dict:
    """Retrain with user-labelled data (seed + corrections) and persist the model."""
    global _model
    model = train(extra)
    with _lock:
        _model = model
    os.makedirs(settings.model_dir, exist_ok=True)
    try:
        joblib.dump(model, os.path.join(settings.model_dir, "categorizer.joblib"))
    except OSError:
        pass
    return {"seed_samples": sum(len(v) for v in SEED.values()), "extra_samples": len(extra), "categories": len(CATEGORIES)}


def classify(text: str, min_conf: float = 0.18) -> tuple[str, float, bool]:
    """Return (category, confidence, is_productive)."""
    text = (text or "").strip()
    if not text:
        return "Other", 0.0, True
    hinted = hint_category(text)
    if hinted:
        return hinted, 0.92, hinted not in NON_PRODUCTIVE
    model = get_model()
    proba = model.predict_proba([text])[0]
    idx = int(proba.argmax())
    cat, conf = model.classes_[idx], float(proba[idx])
    if conf < min_conf:
        return "Other", conf, True
    return cat, conf, cat not in NON_PRODUCTIVE


def is_productive(category: str) -> bool:
    return category not in NON_PRODUCTIVE
