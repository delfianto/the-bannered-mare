"""Tests for bootstrap fixtures service (providers + default prompt template)."""

from sqlalchemy.orm import Session
from src.fixtures.service import seed_database
from src.prompt_template.models import PromptTemplate
from src.provider.models import Provider


def test_seed_database(db: Session) -> None:
    """Test minimal database bootstrap seeding (no model/family fixtures)."""
    seed_database(db)

    providers = db.query(Provider).all()
    assert len(providers) > 0
    openai = db.query(Provider).filter(Provider.provider_type == "openai").first()
    assert openai is not None
    assert openai.name == "OpenAI"

    templates = db.query(PromptTemplate).all()
    assert len(templates) > 0
    default_template = db.query(PromptTemplate).filter(PromptTemplate.is_default).first()
    assert default_template is not None
