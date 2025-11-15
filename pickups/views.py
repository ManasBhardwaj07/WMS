from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse_lazy
from django.views.generic import ListView, CreateView, UpdateView, TemplateView
from django.http import JsonResponse
from django.utils import timezone
from django.shortcuts import redirect, get_object_or_404
from django.contrib import messages

from .forms import (
    PickupRequestForm, PickupStatusForm, DriverAcceptanceForm,
    AdminAssignDriverForm, ProofVerificationForm, ComplaintForm,
    AdminComplaintResponseForm, PickupDeliveryForm, SegregationUpdateForm,
    DisposalFacilityForm
)
from .models import PickupRequest, Complaint, DisposalFacility


def is_driver(user):
    """Check if user is in driver group"""
    if not user.is_authenticated:
        return False
    try:
        return user.groups.filter(name='driver').exists()
    except:
        return False


def is_admin(user):
    """Check if user is admin/staff"""
    return user.is_authenticated and user.is_staff


def is_facility_supervisor(user):
    """Check if user oversees a facility"""
    if not user.is_authenticated:
        return False
    try:
        return user.groups.filter(name='facility_supervisor').exists()
    except:
        return False


def is_regular_user(user):
    """Check if user is regular user (not driver, facility, or admin)"""
    return user.is_authenticated and not any((
        is_driver(user),
        is_admin(user),
        is_facility_supervisor(user),
    ))


class RegularUserRequiredMixin(UserPassesTestMixin):
    """Mixin to restrict access to regular users only"""
    def test_func(self):
        return is_regular_user(self.request.user)
    
    def handle_no_permission(self):
        messages.error(self.request, 'You do not have permission to access this page.')
        if is_admin(self.request.user):
            return redirect('pickups:admin_dashboard')
        elif is_driver(self.request.user):
            return redirect('pickups:collector_dashboard')
        return redirect('home')


class DriverRequiredMixin(UserPassesTestMixin):
    """Mixin to restrict access to drivers only"""
    def test_func(self):
        return is_driver(self.request.user)
    
    def handle_no_permission(self):
        messages.error(self.request, 'You do not have permission to access this page.')
        if is_admin(self.request.user):
            return redirect('pickups:admin_dashboard')
        elif is_regular_user(self.request.user):
            return redirect('pickups:dashboard')
        return redirect('home')


class FacilitySupervisorRequiredMixin(UserPassesTestMixin):
    """Mixin to restrict access to facility supervisors only"""
    def test_func(self):
        return is_facility_supervisor(self.request.user)

    def handle_no_permission(self):
        messages.error(self.request, 'You do not have permission to access this page.')
        if is_admin(self.request.user):
            return redirect('pickups:admin_dashboard')
        if is_driver(self.request.user):
            return redirect('pickups:collector_dashboard')
        if is_regular_user(self.request.user):
            return redirect('pickups:dashboard')
        return redirect('home')


class PickupRequestCreateView(LoginRequiredMixin, RegularUserRequiredMixin, CreateView):
    model = PickupRequest
    form_class = PickupRequestForm
    template_name = 'pickups/request_form.html'
    success_url = reverse_lazy('pickups:dashboard')

    def form_valid(self, form):
        form.instance.requester = self.request.user
        return super().form_valid(form)


class PickupDashboardView(LoginRequiredMixin, RegularUserRequiredMixin, ListView):
    model = PickupRequest
    template_name = 'pickups/dashboard.html'
    context_object_name = 'requests'

    def get_queryset(self):
        return PickupRequest.objects.filter(requester=self.request.user)


class CollectorDashboardView(LoginRequiredMixin, DriverRequiredMixin, ListView):
    model = PickupRequest
    template_name = 'pickups/collector_dashboard.html'
    context_object_name = 'assigned_requests'

    def get_queryset(self):
        # Show all requests assigned to this driver, regardless of status or acceptance
        queryset = PickupRequest.objects.filter(
            assigned_to=self.request.user
        ).select_related('requester', 'disposal_facility').order_by('-created_at')
        return queryset
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Add debug info
        context['current_user'] = self.request.user
        context['current_username'] = self.request.user.username
        # Count all assignments for this user
        context['total_assigned'] = PickupRequest.objects.filter(assigned_to=self.request.user).count()
        return context


class DriverAcceptanceView(LoginRequiredMixin, DriverRequiredMixin, UpdateView):
    model = PickupRequest
    form_class = DriverAcceptanceForm
    template_name = 'pickups/driver_acceptance.html'
    success_url = reverse_lazy('pickups:collector_dashboard')

    def get_queryset(self):
        return PickupRequest.objects.filter(assigned_to=self.request.user, driver_acceptance=PickupRequest.DRIVER_ACCEPTANCE_PENDING)

    def form_valid(self, form):
        pickup = form.instance
        if pickup.driver_acceptance == PickupRequest.DRIVER_ACCEPTANCE_ACCEPTED:
            # Ensure status remains processing until proof uploaded
            if pickup.status != PickupRequest.STATUS_PROCESSING:
                pickup.status = PickupRequest.STATUS_PROCESSING
        response = super().form_valid(form)
        messages.success(self.request, f'Request {pickup.driver_acceptance}ed successfully.')
        return response


class PickupStatusUpdateView(LoginRequiredMixin, DriverRequiredMixin, UpdateView):
    model = PickupRequest
    form_class = PickupStatusForm
    template_name = 'pickups/status_update.html'
    success_url = reverse_lazy('pickups:collector_dashboard')

    def get_queryset(self):
        # Only allow updates if driver has accepted
        return PickupRequest.objects.filter(
            assigned_to=self.request.user,
            driver_acceptance=PickupRequest.DRIVER_ACCEPTANCE_ACCEPTED
        )

    def form_valid(self, form):
        pickup = form.save(commit=False)
        pickup.status = PickupRequest.STATUS_PICKUP_COMPLETED
        pickup.save()
        form.save_m2m()
        self.object = pickup
        messages.success(self.request, 'Proof photo uploaded successfully. Waiting for admin verification.')
        return redirect(self.success_url)


class PickupDeliveryUpdateView(LoginRequiredMixin, DriverRequiredMixin, UpdateView):
    model = PickupRequest
    form_class = PickupDeliveryForm
    template_name = 'pickups/delivery_update.html'
    success_url = reverse_lazy('pickups:collector_dashboard')

    def get_queryset(self):
        return PickupRequest.objects.filter(
            assigned_to=self.request.user,
            driver_acceptance=PickupRequest.DRIVER_ACCEPTANCE_ACCEPTED,
            status__in=[PickupRequest.STATUS_PICKUP_COMPLETED, PickupRequest.STATUS_DELIVERED]
        ).select_related('disposal_facility')

    def form_valid(self, form):
        pickup = self.get_object()
        form.apply_delivery(pickup, self.request.user)
        messages.success(self.request, f'Request #{pickup.id} marked as delivered to {pickup.disposal_facility}.')
        return redirect(self.success_url)


class AdminRequiredMixin(UserPassesTestMixin):
    def test_func(self):
        return self.request.user.is_staff


class AdminDashboardView(LoginRequiredMixin, AdminRequiredMixin, TemplateView):
    template_name = 'pickups/admin_dashboard.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        User = get_user_model()
        
        # Get driver group users
        try:
            from django.contrib.auth.models import Group
            driver_group = Group.objects.get(name='driver')
            drivers = driver_group.user_set.all()
        except:
            drivers = User.objects.none()
        
        # Count users (excluding staff/admins)
        users = User.objects.filter(is_staff=False, is_superuser=False)
        
        ctx['total_users'] = users.count()
        ctx['total_drivers'] = drivers.count()
        ctx['total_requests'] = PickupRequest.objects.count()
        ctx['total_complaints'] = Complaint.objects.count()
        ctx['pending_requests'] = PickupRequest.objects.filter(status=PickupRequest.STATUS_PENDING).count()
        ctx['processing'] = PickupRequest.objects.filter(status=PickupRequest.STATUS_PROCESSING).count()
        ctx['pickup_completed'] = PickupRequest.objects.filter(status=PickupRequest.STATUS_PICKUP_COMPLETED).count()
        ctx['awaiting_delivery'] = PickupRequest.objects.filter(status=PickupRequest.STATUS_PICKUP_COMPLETED).count()
        ctx['delivered'] = PickupRequest.objects.filter(status=PickupRequest.STATUS_DELIVERED).count()
        ctx['awaiting_segregation'] = PickupRequest.objects.filter(
            status=PickupRequest.STATUS_DELIVERED,
            segregation_status__in=['pending', 'in_progress']
        ).count()
        ctx['segregation_in_progress'] = PickupRequest.objects.filter(segregation_status='in_progress').count()
        ctx['segregated'] = PickupRequest.objects.filter(status=PickupRequest.STATUS_SEGREGATED).count()
        ctx['missed'] = PickupRequest.objects.filter(status=PickupRequest.STATUS_MISSED).count()
        ctx['pending_complaints'] = Complaint.objects.filter(status=Complaint.STATUS_PENDING).count()
        ctx['pending_proofs'] = PickupRequest.objects.filter(
            proof_photo__isnull=False,
            proof_verification_status=PickupRequest.PROOF_VERIFICATION_PENDING
        ).count()
        return ctx


class AdminStatsView(LoginRequiredMixin, AdminRequiredMixin, TemplateView):
    def get(self, request, *args, **kwargs):
        User = get_user_model()
        today = timezone.now().date()
        last_7_days = [(today - timezone.timedelta(days=i)) for i in range(6, -1, -1)]
        daily_counts = []
        for d in last_7_days:
            count = PickupRequest.objects.filter(created_at__date=d).count()
            daily_counts.append({'date': d.isoformat(), 'count': count})
        
        try:
            from django.contrib.auth.models import Group
            driver_group = Group.objects.get(name='driver')
            total_drivers = driver_group.user_set.count()
        except:
            total_drivers = 0
        
        data = {
            'totals': {
                'total_users': User.objects.filter(is_staff=False, is_superuser=False).count(),
                'total_drivers': total_drivers,
                'total_requests': PickupRequest.objects.count(),
                'total_complaints': Complaint.objects.count(),
                'pending': PickupRequest.objects.filter(status=PickupRequest.STATUS_PENDING).count(),
                'processing': PickupRequest.objects.filter(status=PickupRequest.STATUS_PROCESSING).count(),
                'pickup_completed': PickupRequest.objects.filter(status=PickupRequest.STATUS_PICKUP_COMPLETED).count(),
                'delivered': PickupRequest.objects.filter(status=PickupRequest.STATUS_DELIVERED).count(),
                'segregated': PickupRequest.objects.filter(status=PickupRequest.STATUS_SEGREGATED).count(),
                'missed': PickupRequest.objects.filter(status=PickupRequest.STATUS_MISSED).count(),
                'pending_complaints': Complaint.objects.filter(status=Complaint.STATUS_PENDING).count(),
                'pending_proofs': PickupRequest.objects.filter(
                    proof_photo__isnull=False,
                    proof_verification_status=PickupRequest.PROOF_VERIFICATION_PENDING
                ).count(),
                'awaiting_delivery': PickupRequest.objects.filter(status=PickupRequest.STATUS_PICKUP_COMPLETED).count(),
                'awaiting_segregation': PickupRequest.objects.filter(
                    status=PickupRequest.STATUS_DELIVERED,
                    segregation_status__in=['pending', 'in_progress']
                ).count(),
                'segregation_in_progress': PickupRequest.objects.filter(segregation_status='in_progress').count(),
            },
            'daily': daily_counts,
        }
        return JsonResponse(data)


class AdminManageRequestsView(LoginRequiredMixin, AdminRequiredMixin, ListView):
    model = PickupRequest
    template_name = 'pickups/admin_manage_requests.html'
    context_object_name = 'requests'
    paginate_by = 20

    def get_queryset(self):
        return PickupRequest.objects.all().select_related(
            'requester',
            'assigned_to',
            'disposal_facility',
            'segregation_facility'
        )


class AdminAssignDriverView(LoginRequiredMixin, AdminRequiredMixin, UpdateView):
    model = PickupRequest
    form_class = AdminAssignDriverForm
    template_name = 'pickups/admin_assign_driver.html'
    success_url = reverse_lazy('pickups:admin_manage_requests')

    def form_valid(self, form):
        # Get the pickup instance
        pickup = self.get_object()
        # Get the assigned driver from the form
        assigned_driver = form.cleaned_data.get('assigned_to')
        
        # Update the assignment
        pickup.assigned_to = assigned_driver
        
        # Ensure status is updated when driver is assigned
        if assigned_driver and pickup.status == PickupRequest.STATUS_PENDING:
            pickup.status = PickupRequest.STATUS_PROCESSING
        
        # Reset driver acceptance when assigning a driver
        if assigned_driver:
            pickup.driver_acceptance = PickupRequest.DRIVER_ACCEPTANCE_PENDING
        
        # Save the pickup request
        pickup.save()
        
        messages.success(self.request, f'Driver "{assigned_driver.username if assigned_driver else "None"}" assigned to request #{pickup.id}. Driver can now see this task in their dashboard.')
        return redirect(self.success_url)


class ProofVerificationView(LoginRequiredMixin, AdminRequiredMixin, UpdateView):
    model = PickupRequest
    form_class = ProofVerificationForm
    template_name = 'pickups/proof_verification.html'
    success_url = reverse_lazy('pickups:admin_manage_requests')

    def get_queryset(self):
        # Only show requests with proof photos pending verification
        return PickupRequest.objects.filter(
            proof_photo__isnull=False,
            proof_verification_status=PickupRequest.PROOF_VERIFICATION_PENDING
        )

    def form_valid(self, form):
        messages.success(self.request, f'Proof verified for request #{form.instance.id}')
        return super().form_valid(form)


class AdminDeliveryUpdateView(LoginRequiredMixin, AdminRequiredMixin, UpdateView):
    model = PickupRequest
    form_class = PickupDeliveryForm
    template_name = 'pickups/admin_delivery_update.html'
    success_url = reverse_lazy('pickups:admin_manage_requests')

    def get_queryset(self):
        return PickupRequest.objects.filter(
            status__in=[PickupRequest.STATUS_PICKUP_COMPLETED, PickupRequest.STATUS_DELIVERED]
        ).select_related('disposal_facility', 'assigned_to')

    def form_valid(self, form):
        pickup = self.get_object()
        delivered_by = pickup.assigned_to or self.request.user
        form.apply_delivery(pickup, delivered_by)
        messages.success(self.request, f'Request #{pickup.id} marked delivered to {pickup.disposal_facility}.')
        return redirect(self.success_url)


class SegregationUpdateView(LoginRequiredMixin, AdminRequiredMixin, UpdateView):
    model = PickupRequest
    form_class = SegregationUpdateForm
    template_name = 'pickups/segregation_update.html'
    success_url = reverse_lazy('pickups:admin_manage_requests')

    def get_queryset(self):
        return PickupRequest.objects.filter(
            status__in=[PickupRequest.STATUS_DELIVERED, PickupRequest.STATUS_SEGREGATED]
        ).select_related('disposal_facility', 'segregation_facility')

    def form_valid(self, form):
        pickup = self.get_object()
        form.apply_segregation(pickup, self.request.user)
        if pickup.segregation_status == 'completed':
            messages.success(self.request, f'Request #{pickup.id} marked as segregated.')
        else:
            messages.success(self.request, f'Segregation status for request #{pickup.id} updated to {pickup.get_segregation_status_display()}.')
        return redirect(self.success_url)


class FacilityListView(LoginRequiredMixin, AdminRequiredMixin, ListView):
    model = DisposalFacility
    template_name = 'pickups/facility_list.html'
    context_object_name = 'facilities'

    def get_queryset(self):
        return DisposalFacility.objects.select_related('supervisor')


class FacilityCreateView(LoginRequiredMixin, AdminRequiredMixin, CreateView):
    model = DisposalFacility
    form_class = DisposalFacilityForm
    template_name = 'pickups/facility_form.html'
    success_url = reverse_lazy('pickups:facility_list')

    def form_valid(self, form):
        messages.success(self.request, f'Facility "{form.cleaned_data["name"]}" created successfully.')
        return super().form_valid(form)


class FacilityUpdateView(LoginRequiredMixin, AdminRequiredMixin, UpdateView):
    model = DisposalFacility
    form_class = DisposalFacilityForm
    template_name = 'pickups/facility_form.html'
    success_url = reverse_lazy('pickups:facility_list')

    def form_valid(self, form):
        messages.success(self.request, f'Facility "{form.cleaned_data["name"]}" updated successfully.')
        return super().form_valid(form)


class FacilitySupervisorDashboardView(LoginRequiredMixin, FacilitySupervisorRequiredMixin, TemplateView):
    template_name = 'pickups/facility_dashboard.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        facility = getattr(self.request.user, 'facility_supervised', None)
        ctx['facility'] = facility
        if facility:
            pickups = facility.pickups.select_related('requester', 'assigned_to').order_by('-delivered_at', '-created_at')
            ctx['recent_pickups'] = pickups[:5]
            ctx['totals'] = {
                'assigned': pickups.count(),
                'delivered': pickups.filter(status=PickupRequest.STATUS_DELIVERED).count(),
                'segregated': pickups.filter(status=PickupRequest.STATUS_SEGREGATED).count(),
                'pending_segregation': pickups.filter(
                    status=PickupRequest.STATUS_DELIVERED,
                    segregation_status__in=['pending', 'in_progress']
                ).count(),
            }
        return ctx


class FacilitySupervisorManageView(LoginRequiredMixin, FacilitySupervisorRequiredMixin, UpdateView):
    form_class = DisposalFacilityForm
    template_name = 'pickups/facility_form.html'
    success_url = reverse_lazy('pickups:facility_dashboard')

    def get_object(self, queryset=None):
        return getattr(self.request.user, 'facility_supervised', None)

    def dispatch(self, request, *args, **kwargs):
        facility = self.get_object()
        if facility is None:
            messages.error(request, 'No facility profile is linked to your account yet.')
            return redirect('pickups:facility_dashboard')
        self.object = facility
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        messages.success(self.request, 'Facility details updated successfully.')
        return super().form_valid(form)


class ComplaintCreateView(LoginRequiredMixin, RegularUserRequiredMixin, CreateView):
    model = Complaint
    form_class = ComplaintForm
    template_name = 'pickups/complaint_form.html'
    success_url = reverse_lazy('pickups:dashboard')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        form.instance.user = self.request.user
        messages.success(self.request, 'Complaint submitted successfully. We will review it soon.')
        return super().form_valid(form)


class AdminComplaintsView(LoginRequiredMixin, AdminRequiredMixin, ListView):
    model = Complaint
    template_name = 'pickups/admin_complaints.html'
    context_object_name = 'complaints'
    paginate_by = 20

    def get_queryset(self):
        return Complaint.objects.all().select_related('user', 'pickup_request')


class AdminComplaintResponseView(LoginRequiredMixin, AdminRequiredMixin, UpdateView):
    model = Complaint
    form_class = AdminComplaintResponseForm
    template_name = 'pickups/admin_complaint_response.html'
    success_url = reverse_lazy('pickups:admin_complaints')

    def form_valid(self, form):
        complaint = form.save(commit=False)
        if complaint.status in {Complaint.STATUS_RESOLVED, Complaint.STATUS_DISMISSED}:
            complaint.resolved_at = timezone.now()
        else:
            complaint.resolved_at = None
        complaint.save()
        messages.success(self.request, f'Complaint #{complaint.id} updated successfully.')
        return redirect(self.success_url)


class ComplaintListView(LoginRequiredMixin, ListView):
    model = Complaint
    template_name = 'pickups/complaint_list.html'
    context_object_name = 'complaints'

    def get_queryset(self):
        return Complaint.objects.filter(user=self.request.user).select_related('pickup_request').order_by('-created_at')
