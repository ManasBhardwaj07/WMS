from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django import forms
from .models import PickupRequest, Complaint, DisposalFacility


class PickupRequestAdminForm(forms.ModelForm):
    """Custom form to restrict assigned_to field to drivers only"""
    class Meta:
        model = PickupRequest
        fields = '__all__'
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        User = get_user_model()
        # Only show users who are in the driver group
        try:
            driver_group = Group.objects.get(name='driver')
            self.fields['assigned_to'].queryset = driver_group.user_set.all().order_by('username')
        except Group.DoesNotExist:
            self.fields['assigned_to'].queryset = User.objects.none()
        
        # Add help text
        if self.fields['assigned_to'].queryset.exists():
            self.fields['assigned_to'].help_text = f"Only drivers are shown. {self.fields['assigned_to'].queryset.count()} driver(s) available."
        else:
            self.fields['assigned_to'].help_text = "No drivers available. Register users as drivers first."


@admin.register(PickupRequest)
class PickupRequestAdmin(admin.ModelAdmin):
    form = PickupRequestAdminForm
    list_display = ('id', 'requester', 'waste_type', 'scheduled_date', 'status', 'assigned_to', 'driver_acceptance', 'proof_verification_status', 'created_at')
    list_filter = ('status', 'driver_acceptance', 'proof_verification_status', 'scheduled_date', 'created_at')
    search_fields = ('requester__username', 'address', 'waste_type')
    list_editable = ('assigned_to',)
    
    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        # For list_editable, we need to restrict the queryset
        if 'assigned_to' in form.base_fields:
            User = get_user_model()
            try:
                driver_group = Group.objects.get(name='driver')
                form.base_fields['assigned_to'].queryset = driver_group.user_set.all().order_by('username')
            except Group.DoesNotExist:
                form.base_fields['assigned_to'].queryset = User.objects.none()
        return form
    
    def get_changelist_formset(self, request, **kwargs):
        """Override to restrict queryset for list_editable fields"""
        formset = super().get_changelist_formset(request, **kwargs)
        # Restrict assigned_to field to drivers only
        if hasattr(formset.form.base_fields, 'assigned_to'):
            User = get_user_model()
            try:
                driver_group = Group.objects.get(name='driver')
                formset.form.base_fields['assigned_to'].queryset = driver_group.user_set.all().order_by('username')
            except Group.DoesNotExist:
                formset.form.base_fields['assigned_to'].queryset = User.objects.none()
        return formset

    def save_model(self, request, obj, form, change):
        # Validate that assigned_to is a driver
        if obj.assigned_to:
            if not obj.assigned_to.groups.filter(name='driver').exists():
                from django.contrib import messages
                messages.error(request, f'User "{obj.assigned_to.username}" is not a driver. Only drivers can be assigned to pickup requests.')
                obj.assigned_to = None
        
        # Track if assigned_to changed
        if change:
            old_obj = PickupRequest.objects.get(pk=obj.pk)
            old_assigned_to = old_obj.assigned_to
        else:
            old_assigned_to = None
        
        # Save the model (this will trigger the model's save method)
        super().save_model(request, obj, form, change)
        
        # If assigned_to changed and is now set, ensure status and driver_acceptance are correct
        if change and obj.assigned_to and obj.assigned_to != old_assigned_to:
            if obj.status == PickupRequest.STATUS_PENDING:
                obj.status = PickupRequest.STATUS_PROCESSING
            obj.driver_acceptance = PickupRequest.DRIVER_ACCEPTANCE_PENDING
            obj.save(update_fields=['status', 'driver_acceptance'])
    
    def save_formset(self, request, form, formset, change):
        """Handle bulk updates from list_editable"""
        instances = formset.save(commit=False)
        for instance in instances:
            # Validate that assigned_to is a driver
            if instance.assigned_to:
                if not instance.assigned_to.groups.filter(name='driver').exists():
                    from django.contrib import messages
                    messages.error(request, f'User "{instance.assigned_to.username}" is not a driver. Assignment cleared.')
                    instance.assigned_to = None
                else:
                    # Check if assigned_to changed
                    if instance.pk:
                        try:
                            old_instance = PickupRequest.objects.get(pk=instance.pk)
                            if old_instance.assigned_to != instance.assigned_to:
                                # Update status if it was pending
                                if instance.status == PickupRequest.STATUS_PENDING:
                                    instance.status = PickupRequest.STATUS_PROCESSING
                                # Reset driver acceptance
                                instance.driver_acceptance = PickupRequest.DRIVER_ACCEPTANCE_PENDING
                        except PickupRequest.DoesNotExist:
                            pass
            instance.save()
        formset.save_m2m()


@admin.register(DisposalFacility)
class DisposalFacilityAdmin(admin.ModelAdmin):
    list_display = ('name', 'facility_type', 'address', 'contact_person', 'contact_phone', 'supervisor')
    list_filter = ('facility_type',)
    search_fields = ('name', 'address', 'contact_person', 'supervisor__username')


@admin.register(Complaint)
class ComplaintAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'subject', 'status', 'pickup_request', 'created_at')
    list_filter = ('status', 'created_at')
    search_fields = ('user__username', 'subject', 'description')
