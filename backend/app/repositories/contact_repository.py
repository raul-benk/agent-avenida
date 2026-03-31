from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.contact import Contact


class ContactRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, *, name: str | None, phone: str | None, email: str | None) -> Contact:
        contact = Contact(name=name, phone=phone, email=email)
        self.db.add(contact)
        self.db.flush()
        return contact

    def update_partial(self, contact: Contact, *, name: str | None, phone: str | None, email: str | None) -> Contact:
        if name and not contact.name:
            contact.name = name
        if phone and not contact.phone:
            contact.phone = phone
        if email and not contact.email:
            contact.email = email
        self.db.flush()
        return contact
