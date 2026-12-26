from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField, TextAreaField, IntegerField
from wtforms.validators import Length, EqualTo, Email, DataRequired, ValidationError, NumberRange
from market.models import User


class RegisterForm(FlaskForm):
    def validate_username(self, username_to_check):
        user = User.query.filter_by(username=(username_to_check.data or '').strip()).first()
        if user:
            raise ValidationError('Username already exists! Please try a different username')

    def validate_email_address(self, email_address_to_check):
        normalized = (email_address_to_check.data or '').strip().lower()
        email_address = User.query.filter_by(email_address=normalized).first()
        if email_address:
            raise ValidationError('Email Address already exists! Please try a different email address')

    username = StringField(label='User Name:', validators=[Length(min=2, max=30), DataRequired()])
    email_address = StringField(label='Email Address:', validators=[Email(), DataRequired()])
    password1 = PasswordField(label='Password:', validators=[Length(min=6), DataRequired()])
    password2 = PasswordField(label='Confirm Password:', validators=[EqualTo('password1'), DataRequired()])
    submit = SubmitField(label='Create Account')


class LoginForm(FlaskForm):
    username = StringField(label='User Name:', validators=[DataRequired()])
    password = PasswordField(label='Password:', validators=[DataRequired()])
    submit = SubmitField(label='Sign in')


class PurchaseItemForm(FlaskForm):
    submit = SubmitField(label='Purchase Item!')


class RelistItemForm(FlaskForm):
    submit = SubmitField(label='Relist Item')


class ReviewForm(FlaskForm):
    rating = IntegerField(label='Rating', validators=[DataRequired(), NumberRange(min=1, max=5)])
    comment = TextAreaField(label='Comment', validators=[DataRequired(), Length(min=5, max=500)])
    submit = SubmitField(label='Submit Review')

# Lightweight form used only for CSRF protection on cart action buttons
class CSRFForm(FlaskForm):
    pass