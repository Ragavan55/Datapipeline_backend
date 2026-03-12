from sqlalchemy.orm import Session
from app.models.models import ChatSession, ChatMessage, CleaningRule
from app.utils.logger import log_structured
from typing import Dict, Any


class ChatService:
    def __init__(self, db: Session, logger=None):
        self.db = db
        self.logger = logger

    def create_session(self, user_id: str, dataset_id: str = None) -> ChatSession:
        s = ChatSession(user_id=user_id, dataset_id=dataset_id)
        self.db.add(s)
        self.db.commit()
        self.db.refresh(s)
        return s

    def add_message(self, session_id: str, sender: str, text: str) -> ChatMessage:
        m = ChatMessage(session_id=session_id, sender=sender, message_text=text)
        self.db.add(m)
        self.db.commit()
        self.db.refresh(m)
        # simple parsing: create a cleaning rule for patterns
        if sender == "user":
            self._parse_and_create_rules(session_id, text)
        return m

    def _parse_and_create_rules(self, session_id: str, text: str):
        # very naive parsing
        if "duplicate" in text.lower():
            # extract columns after 'based on'
            if "based on" in text.lower():
                parts = text.lower().split("based on", 1)[1]
                cols = [c.strip() for c in parts.replace("and",",").split(",") if c.strip()]
            else:
                cols = []
            rule = CleaningRule(dataset_id=None, name="drop_duplicates_from_chat", rule_type="drop_duplicates", rule_definition_json={"keys": cols})
            self.db.add(rule)
            self.db.commit()
            log_structured(self.logger or __import__("logging").getLogger(__name__), "rule_created_from_chat", rule_id=rule.id, session_id=session_id)
