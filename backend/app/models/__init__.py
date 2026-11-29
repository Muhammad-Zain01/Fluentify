"""Export all models so importing this package registers Alembic metadata."""

from app.models.ai_settings import AiSettings
from app.models.learner_settings import LearnerSettings
from app.models.lessons import (
    CustomLesson,
    LessonAttempt,
    LessonEvidence,
    LessonReview,
    StudyPlan,
    StudyPlanItem,
)
from app.models.memory import MistakePattern, PersonalMemory
from app.models.message import Message
from app.models.progress import ProgressReport, ProgressSegmentAnalysis
from app.models.session import Session
from app.models.vocabulary import VocabularyItem

__all__ = [
    "Session",
    "Message",
    "VocabularyItem",
    "LearnerSettings",
    "AiSettings",
    "PersonalMemory",
    "MistakePattern",
    "ProgressReport",
    "ProgressSegmentAnalysis",
    "CustomLesson",
    "LessonAttempt",
    "LessonEvidence",
    "LessonReview",
    "StudyPlan",
    "StudyPlanItem",
]
