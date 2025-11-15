from django import forms
from django.utils import timezone
from .models import PickupRequest, Complaint, DisposalFacility

FIELD_BASE_CLASS = 'mt-2 w-full rounded-2xl border border-slate-200 bg-slate-50 px-4 py-3 text-slate-700 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/30'


class PickupRequestForm(forms.ModelForm):
    class Meta:
        model = PickupRequest
        fields = ['waste_type', 'address', 'scheduled_date', 'photo', 'notes']
        widgets = {
            'scheduled_date': forms.DateInput(attrs={'type': 'date'}),
            'notes': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Provide landmarks, gate codes, or special instructions'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            css = FIELD_BASE_CLASS
            if name == 'photo':
                field.widget.attrs.update({'class': 'text-sm text-slate-600'})
                continue
            field.widget.attrs.setdefault('class', css)


class PickupStatusForm(forms.ModelForm):
    class Meta:
        model = PickupRequest
        fields = ['proof_photo', 'notes']
        widgets = {
            'notes': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Optional: describe any issues or next steps'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if name == 'proof_photo':
                field.widget.attrs.update({'class': 'text-sm text-slate-600'})
                field.required = True
            else:
                field.widget.attrs.setdefault('class', FIELD_BASE_CLASS)


class DriverAcceptanceForm(forms.ModelForm):
    class Meta:
        model = PickupRequest
        fields = ['driver_acceptance', 'notes']
        widgets = {
            'notes': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Optional: add any notes about acceptance or rejection'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['driver_acceptance'].choices = [
            (PickupRequest.DRIVER_ACCEPTANCE_ACCEPTED, 'Accept'),
            (PickupRequest.DRIVER_ACCEPTANCE_REJECTED, 'Reject'),
        ]
        for name, field in self.fields.items():
            field.widget.attrs.setdefault('class', FIELD_BASE_CLASS)


class AdminAssignDriverForm(forms.ModelForm):
    class Meta:
        model = PickupRequest
        fields = ['assigned_to']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from django.contrib.auth import get_user_model
        from django.contrib.auth.models import Group
        User = get_user_model()
        # Get users in the driver group
        try:
            driver_group = Group.objects.get(name='driver')
            self.fields['assigned_to'].queryset = driver_group.user_set.all()
        except Group.DoesNotExist:
            self.fields['assigned_to'].queryset = User.objects.none()
        self.fields['assigned_to'].widget.attrs.update({'class': FIELD_BASE_CLASS})


class ProofVerificationForm(forms.ModelForm):
    class Meta:
        model = PickupRequest
        fields = ['proof_verification_status', 'notes']
        widgets = {
            'notes': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Optional: add verification notes'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['proof_verification_status'].choices = [
            (PickupRequest.PROOF_VERIFICATION_VERIFIED, 'Verified'),
        ]
        for name, field in self.fields.items():
            field.widget.attrs.setdefault('class', FIELD_BASE_CLASS)


class ComplaintForm(forms.ModelForm):
    class Meta:
        model = Complaint
        fields = ['pickup_request', 'subject', 'description']
        widgets = {
            'subject': forms.TextInput(attrs={'placeholder': 'Brief summary of your complaint'}),
            'description': forms.Textarea(attrs={'rows': 5, 'placeholder': 'Describe your complaint in detail'}),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        if user:
            # Only show pickup requests for this user
            self.fields['pickup_request'].queryset = PickupRequest.objects.filter(requester=user)
        else:
            self.fields['pickup_request'].queryset = PickupRequest.objects.none()
        self.fields['pickup_request'].required = False
        for name, field in self.fields.items():
            field.widget.attrs.setdefault('class', FIELD_BASE_CLASS)


class AdminComplaintResponseForm(forms.ModelForm):
    class Meta:
        model = Complaint
        fields = ['status', 'admin_response']
        widgets = {
            'admin_response': forms.Textarea(attrs={'rows': 4, 'placeholder': 'Provide a detailed response or resolution notes'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['status'].choices = [
            (Complaint.STATUS_PENDING, 'Pending'),
            (Complaint.STATUS_RESOLVED, 'Resolved'),
            (Complaint.STATUS_DISMISSED, 'Dismissed'),
        ]
        for name, field in self.fields.items():
            field.widget.attrs.setdefault('class', FIELD_BASE_CLASS)


class PickupDeliveryForm(forms.ModelForm):
    delivered_now = forms.BooleanField(
        required=False,
        label='Mark delivered now',
        initial=True,
        help_text='Uncheck if you want to set a different delivery time.',
    )
    delivered_at = forms.DateTimeField(
        required=False,
        widget=forms.DateTimeInput(attrs={'type': 'datetime-local'}),
        label='Delivered at',
    )

    class Meta:
        model = PickupRequest
        fields = ['disposal_facility', 'delivery_notes']
        widgets = {
            'delivery_notes': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Add delivery details, issues, or gate logs'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['disposal_facility'].queryset = DisposalFacility.objects.all()
        self.fields['disposal_facility'].widget.attrs.setdefault('class', FIELD_BASE_CLASS)
        self.fields['disposal_facility'].required = True
        if not self.fields['disposal_facility'].queryset.exists():
            self.fields['disposal_facility'].help_text = 'No disposal facilities available. Please ask an administrator to add one.'
        if self.instance and self.instance.pk and self.instance.delivered_at:
            self.fields['delivered_now'].initial = False
            self.fields['delivered_at'].initial = self.instance.delivered_at.strftime('%Y-%m-%dT%H:%M')
        for name, field in self.fields.items():
            if name != 'disposal_facility':
                field.widget.attrs.setdefault('class', FIELD_BASE_CLASS)

    def clean(self):
        cleaned = super().clean()
        delivered_now = cleaned.get('delivered_now')
        delivered_at = cleaned.get('delivered_at')
        if not delivered_now and not delivered_at:
            self.add_error('delivered_at', 'Please provide a delivery timestamp or keep "Mark delivered now" selected.')
        return cleaned

    def apply_delivery(self, pickup, user):
        delivered_now = self.cleaned_data.get('delivered_now', True)
        delivered_at = self.cleaned_data.get('delivered_at')
        if delivered_now or not delivered_at:
            delivered_at = timezone.now()
        pickup.disposal_facility = self.cleaned_data['disposal_facility']
        pickup.delivery_notes = self.cleaned_data.get('delivery_notes', '')
        pickup.delivered_by = user
        pickup.delivered_at = delivered_at
        pickup.status = PickupRequest.STATUS_DELIVERED
        if pickup.segregation_status == 'pending':
            pickup.segregated_at = None
        pickup.save(update_fields=[
            'disposal_facility',
            'delivery_notes',
            'delivered_by',
            'delivered_at',
            'status',
        ])
        return pickup


class SegregationUpdateForm(forms.ModelForm):
    class Meta:
        model = PickupRequest
        fields = [
            'segregation_status',
            'segregation_facility',
            'is_recyclable',
            'is_compostable',
            'is_non_recyclable',
            'segregation_notes',
        ]
        widgets = {
            'segregation_notes': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Add notes about segregation or further processing'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['segregation_facility'].queryset = DisposalFacility.objects.all()
        self.fields['segregation_facility'].widget.attrs.setdefault('class', FIELD_BASE_CLASS)
        if not self.fields['segregation_facility'].queryset.exists():
            self.fields['segregation_facility'].help_text = 'No facilities available. Add a disposal/segregation facility first.'
        for name, field in self.fields.items():
            if getattr(field.widget, 'input_type', None) == 'checkbox':
                field.widget.attrs.setdefault('class', 'h-4 w-4 rounded border-slate-300 text-primary focus:ring-primary/30')
            else:
                field.widget.attrs.setdefault('class', FIELD_BASE_CLASS)
        if self.instance and self.instance.pk:
            self.fields['segregation_status'].initial = self.instance.segregation_status
            if self.instance.segregated_at:
                self.fields['segregation_status'].initial = 'completed'
            if self.instance.is_recyclable:
                self.fields['is_recyclable'].initial = True
            if self.instance.is_compostable:
                self.fields['is_compostable'].initial = True
            if self.instance.is_non_recyclable:
                self.fields['is_non_recyclable'].initial = True

    def clean(self):
        cleaned = super().clean()
        status = cleaned.get('segregation_status')
        facility = cleaned.get('segregation_facility')
        if status in ('in_progress', 'completed') and not facility:
            self.add_error('segregation_facility', 'Select the facility where segregation is happening.')
        return cleaned

    def apply_segregation(self, pickup, user=None):
        status = self.cleaned_data['segregation_status']
        pickup.segregation_status = status
        pickup.segregation_facility = self.cleaned_data.get('segregation_facility')
        pickup.is_recyclable = self.cleaned_data.get('is_recyclable', False)
        pickup.is_compostable = self.cleaned_data.get('is_compostable', False)
        pickup.is_non_recyclable = self.cleaned_data.get('is_non_recyclable', False)
        pickup.segregation_notes = self.cleaned_data.get('segregation_notes', '')
        if status == 'completed':
            pickup.segregated_at = timezone.now()
            pickup.status = PickupRequest.STATUS_SEGREGATED
        else:
            pickup.segregated_at = None
            if pickup.status == PickupRequest.STATUS_SEGREGATED:
                pickup.status = PickupRequest.STATUS_DELIVERED
        pickup.save(update_fields=[
            'segregation_status',
            'segregation_facility',
            'is_recyclable',
            'is_compostable',
            'is_non_recyclable',
            'segregation_notes',
            'segregated_at',
            'status',
        ])
        return pickup


class DisposalFacilityForm(forms.ModelForm):
    class Meta:
        model = DisposalFacility
        fields = ['name', 'facility_type', 'address', 'contact_person', 'contact_phone']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            field.widget.attrs.setdefault('class', FIELD_BASE_CLASS)
            if name == 'name':
                field.widget.attrs.setdefault('placeholder', 'EcoDrop Recycling Center')
            if name == 'address':
                field.widget.attrs.setdefault('placeholder', '123 Green Ave, Ward 5')
            if name == 'contact_phone':
                field.widget.attrs.setdefault('placeholder', '+1 555 123 4567')

