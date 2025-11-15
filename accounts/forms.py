from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.forms import UserCreationForm

from pickups.models import DisposalFacility

FIELD_CLASS = 'mt-2 w-full rounded-2xl border border-slate-200 bg-slate-50 px-4 py-3 text-slate-700 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/30'
ROLE_CHOICES = (
    ('user', 'Citizen'),
    ('driver', 'Driver'),
    ('facility', 'Facility Supervisor'),
)


class UserRegistrationForm(UserCreationForm):
    email = forms.EmailField(
        required=True,
        label='Email address',
        widget=forms.EmailInput(attrs={'autocomplete': 'email'})
    )
    role = forms.ChoiceField(
        choices=ROLE_CHOICES,
        widget=forms.HiddenInput(),
        initial='user'
    )
    facility_name = forms.CharField(
        required=False,
        label='Facility name',
        max_length=DisposalFacility._meta.get_field('name').max_length,
    )
    facility_type = forms.ChoiceField(
        required=False,
        label='Facility type',
        choices=DisposalFacility.FACILITY_TYPE_CHOICES,
    )
    facility_address = forms.CharField(
        required=False,
        label='Facility address',
        max_length=DisposalFacility._meta.get_field('address').max_length,
    )
    facility_contact_person = forms.CharField(
        required=False,
        label='Contact person',
        max_length=DisposalFacility._meta.get_field('contact_person').max_length,
    )
    facility_contact_phone = forms.CharField(
        required=False,
        label='Contact phone',
        max_length=DisposalFacility._meta.get_field('contact_phone').max_length,
    )

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("username", "email", "password1", "password2")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['role'].choices = ROLE_CHOICES
        self.fields['role'].widget = forms.HiddenInput()
        self.fields['role'].initial = 'user'
        placeholders = {
            'username': 'Choose a unique username',
            'email': 'you@example.com',
            'password1': 'Create a strong password',
            'password2': 'Confirm your password',
            'facility_name': 'EcoDrop Recycling Center',
            'facility_address': '123 Green Avenue, Ward 5',
            'facility_contact_person': 'Supervisor name',
            'facility_contact_phone': '+1 555 123 4567',
        }
        self.fields['facility_type'].initial = DisposalFacility.TYPE_LANDFILL
        for name, field in self.fields.items():
            if name == 'role':
                continue
            field.widget.attrs.setdefault('class', FIELD_CLASS)
            if name in placeholders:
                field.widget.attrs.setdefault('placeholder', placeholders[name])
            # Simplify default help text
            if field.help_text:
                field.help_text = field.help_text.replace('This value may contain only', 'Use only')

    def clean(self):
        cleaned = super().clean()
        role = cleaned.get('role', 'user')
        if role == 'facility':
            required_fields = [
                'facility_name',
                'facility_type',
                'facility_address',
                'facility_contact_person',
                'facility_contact_phone',
            ]
            for field_name in required_fields:
                if not cleaned.get(field_name):
                    self.add_error(field_name, 'This field is required for facility supervisors.')
        return cleaned

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip()
        if not email:
            raise forms.ValidationError('Please provide your email address.')
        User = get_user_model()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('This email address is already in use.')
        return email

    def clean_role(self):
        role = self.cleaned_data.get('role', 'user')
        valid = {value for value, _ in ROLE_CHOICES}
        if role not in valid:
            return 'user'
        return role

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        role = self.cleaned_data.get('role', 'user')
        self._role_to_assign = role
        if commit:
            user.save()
            self._assign_role_group(user)
            if role == 'facility':
                self._create_facility_profile(user)
        else:
            original_save_m2m = self.save_m2m
            def save_m2m_with_role():
                original_save_m2m()
                if self.instance.pk:
                    self._assign_role_group(self.instance)
                    if role == 'facility':
                        self._create_facility_profile(self.instance)
            self.save_m2m = save_m2m_with_role
        return user

    def _assign_role_group(self, user):
        role = getattr(self, '_role_to_assign', 'user')
        if role == 'driver':
            driver_group, _ = Group.objects.get_or_create(name='driver')
            user.groups.add(driver_group)
        elif role == 'facility':
            facility_group, _ = Group.objects.get_or_create(name='facility_supervisor')
            user.groups.add(facility_group)

    def _create_facility_profile(self, user):
        DisposalFacility.objects.update_or_create(
            supervisor=user,
            defaults={
                'name': self.cleaned_data.get('facility_name'),
                'facility_type': self.cleaned_data.get('facility_type'),
                'address': self.cleaned_data.get('facility_address', ''),
                'contact_person': self.cleaned_data.get('facility_contact_person', ''),
                'contact_phone': self.cleaned_data.get('facility_contact_phone', ''),
            }
        )

