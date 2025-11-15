from django.contrib.auth import authenticate, login
from django.urls import reverse_lazy
from django.views.generic import CreateView, TemplateView
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect
from django.contrib import messages
from django.views.decorators.csrf import ensure_csrf_cookie, csrf_protect
from django.utils.decorators import method_decorator

from .forms import UserRegistrationForm


def is_driver(user):
    """Check if user is in driver group"""
    return user.is_authenticated and user.groups.filter(name='driver').exists()


def is_admin(user):
    """Check if user is admin/staff"""
    return user.is_authenticated and user.is_staff


def is_facility_supervisor(user):
    """Check if user is facility supervisor"""
    return user.is_authenticated and user.groups.filter(name='facility_supervisor').exists()


def is_regular_user(user):
    """Check if user is regular user (not driver, facility, or admin)"""
    return user.is_authenticated and not any((
        is_driver(user),
        is_admin(user),
        is_facility_supervisor(user),
    ))


class RegisterView(CreateView):
    form_class = UserRegistrationForm
    template_name = 'accounts/register.html'

    def form_valid(self, form):
        response = super().form_valid(form)
        self.role = form.cleaned_data.get('role', 'user')
        return response

    def get_success_url(self):
        role = getattr(self, 'role', 'user')
        if role == 'driver':
            return reverse_lazy('pickups:collector_dashboard')
        if role == 'facility':
            return reverse_lazy('pickups:facility_dashboard')
        return reverse_lazy('pickups:dashboard')


@method_decorator(ensure_csrf_cookie, name='dispatch')
@method_decorator(csrf_protect, name='post')
class RoleLoginView(TemplateView):
    template_name = 'registration/login.html'

    def post(self, request, *args, **kwargs):
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        role = request.POST.get('role', 'user')

        if not username or not password:
            messages.error(request, 'Please enter both username and password.')
            return self.get(request, *args, **kwargs)

        # Authenticate the user
        user = authenticate(request, username=username, password=password)
        
        if user is not None:
            # Login the user
            login(request, user)
            
            # Redirect based on actual user role
            if is_admin(user):
                return redirect('pickups:admin_dashboard')
            elif is_driver(user):
                return redirect('pickups:collector_dashboard')
            elif is_facility_supervisor(user):
                return redirect('pickups:facility_dashboard')
            else:
                return redirect('pickups:dashboard')
        else:
            messages.error(request, 'Invalid username or password. Please try again.')
            return self.get(request, *args, **kwargs)


class ProfileView(LoginRequiredMixin, TemplateView):
    template_name = 'accounts/profile.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['is_driver'] = is_driver(self.request.user)
        ctx['is_admin'] = is_admin(self.request.user)
        ctx['is_facility'] = is_facility_supervisor(self.request.user)
        ctx['is_regular_user'] = is_regular_user(self.request.user)
        if ctx['is_facility']:
            ctx['facility'] = getattr(self.request.user, 'facility_supervised', None)
        return ctx
