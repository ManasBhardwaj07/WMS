def user_role(request):
    """Add user role information to template context"""
    if not request.user.is_authenticated:
        return {
            'is_driver': False,
            'is_admin': False,
            'is_facility': False,
            'is_regular_user': False
        }

    is_admin = request.user.is_staff
    is_driver = request.user.groups.filter(name='driver').exists()
    is_facility = request.user.groups.filter(name='facility_supervisor').exists()
    is_regular_user = not any((is_admin, is_driver, is_facility))

    return {
        'is_driver': is_driver,
        'is_admin': is_admin,
        'is_facility': is_facility,
        'is_regular_user': is_regular_user,
    }

