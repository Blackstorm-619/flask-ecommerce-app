"""WTForms definitions. Every form carries a CSRF token via Flask-WTF."""

from __future__ import annotations

from flask_wtf import FlaskForm
from wtforms import IntegerField, PasswordField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Email, EqualTo, Length, NumberRange, ValidationError

from market.models import User


class RegisterForm(FlaskForm):
    """Sign-up form; rejects usernames/emails that are already registered."""

    username = StringField(label="User Name:", validators=[Length(min=2, max=30), DataRequired()])
    email_address = StringField(label="Email Address:", validators=[Email(), DataRequired()])
    password1 = PasswordField(label="Password:", validators=[Length(min=6), DataRequired()])
    password2 = PasswordField(label="Confirm Password:", validators=[EqualTo("password1"), DataRequired()])
    submit = SubmitField(label="Create Account")

    def validate_username(self, field: StringField) -> None:
        """Reject a username that is already taken (compared after trimming)."""
        if User.query.filter_by(username=(field.data or "").strip()).first():
            raise ValidationError("Username already exists! Please try a different username")

    def validate_email_address(self, field: StringField) -> None:
        """Reject an email that is already registered (case-insensitive)."""
        normalized = (field.data or "").strip().lower()
        if User.query.filter_by(email_address=normalized).first():
            raise ValidationError("Email Address already exists! Please try a different email address")


class LoginForm(FlaskForm):
    """Username + password login."""

    username = StringField(label="User Name:", validators=[DataRequired()])
    password = PasswordField(label="Password:", validators=[DataRequired()])
    submit = SubmitField(label="Sign in")


class PurchaseItemForm(FlaskForm):
    """Confirm-purchase button (Buy Now); carries only the CSRF token."""

    submit = SubmitField(label="Purchase Item!")


class RelistItemForm(FlaskForm):
    """Confirm-relist button for an owned item; carries only the CSRF token."""

    submit = SubmitField(label="Relist Item")


class ReviewForm(FlaskForm):
    """Star rating (1-5) and comment for a purchased item."""

    rating = IntegerField(label="Rating", validators=[DataRequired(), NumberRange(min=1, max=5)])
    comment = TextAreaField(label="Comment", validators=[DataRequired(), Length(min=5, max=500)])
    submit = SubmitField(label="Submit Review")


class CSRFForm(FlaskForm):
    """Field-less form used only to render a CSRF token on cart action buttons."""
