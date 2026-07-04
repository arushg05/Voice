from sqlalchemy import Column, Integer, String, DateTime, Text
from vocaltrade.db.database import Base

class OrderTransitionModel(Base):
    __tablename__ = "order_transitions"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(String, index=True, nullable=False)
    state = Column(String, nullable=False)
    payload_hash = Column(String, nullable=False)
    payload_json = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False)
    notes = Column(Text, nullable=True)
