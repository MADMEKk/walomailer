from app.extensions import db
from app.models.user import utcnow


class Contact(db.Model):
    __tablename__ = "contacts"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    first_name = db.Column(db.String(120), nullable=True)
    last_name = db.Column(db.String(120), nullable=True)
    company = db.Column(db.String(255), nullable=True)
    custom_fields = db.Column(db.JSON, default=dict, nullable=False)
    source = db.Column(db.String(120), default="manual", nullable=False)
    consent_status = db.Column(db.String(32), default="subscribed", nullable=False)  # subscribed, unsubscribed, suppressed
    suppressed_reason = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    group_memberships = db.relationship(
        "ContactGroupMember", back_populates="contact", cascade="all, delete-orphan"
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "email": self.email,
            "first_name": self.first_name,
            "last_name": self.last_name,
            "company": self.company,
            "custom_fields": self.custom_fields or {},
            "source": self.source,
            "consent_status": self.consent_status,
            "suppressed_reason": self.suppressed_reason,
            "groups": [m.group_id for m in self.group_memberships],
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class ContactGroup(db.Model):
    __tablename__ = "contact_groups"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    description = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    members = db.relationship(
        "ContactGroupMember", back_populates="group", cascade="all, delete-orphan"
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "member_count": len(self.members),
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class ContactGroupMember(db.Model):
    __tablename__ = "contact_group_members"

    id = db.Column(db.Integer, primary_key=True)
    group_id = db.Column(db.Integer, db.ForeignKey("contact_groups.id", ondelete="CASCADE"), nullable=False)
    contact_id = db.Column(db.Integer, db.ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (db.UniqueConstraint("group_id", "contact_id", name="uq_group_contact"),)

    group = db.relationship("ContactGroup", back_populates="members")
    contact = db.relationship("Contact", back_populates="group_memberships")
