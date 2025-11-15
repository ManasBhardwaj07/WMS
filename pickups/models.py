from django.db import models
from django.contrib.auth import get_user_model


class DisposalFacility(models.Model):
    TYPE_LANDFILL = 'landfill'
    TYPE_COMPOST = 'compost'
    TYPE_RECYCLING = 'recycling'
    TYPE_MUNICIPAL = 'municipal'
    TYPE_OTHER = 'other'

    FACILITY_TYPE_CHOICES = [
        (TYPE_LANDFILL, 'Landfill'),
        (TYPE_COMPOST, 'Composting Plant'),
        (TYPE_RECYCLING, 'Recycling Center'),
        (TYPE_MUNICIPAL, 'Municipal Waste Facility'),
        (TYPE_OTHER, 'Other'),
    ]

    name = models.CharField(max_length=150)
    facility_type = models.CharField(max_length=20, choices=FACILITY_TYPE_CHOICES, default=TYPE_OTHER)
    address = models.CharField(max_length=255, blank=True)
    contact_person = models.CharField(max_length=120, blank=True)
    contact_phone = models.CharField(max_length=50, blank=True)
    supervisor = models.OneToOneField(
        get_user_model(),
        on_delete=models.SET_NULL,
        related_name='facility_supervised',
        blank=True,
        null=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self) -> str:
        return f'{self.name} ({self.get_facility_type_display()})'


class PickupRequest(models.Model):
    STATUS_PENDING = 'pending'
    STATUS_PROCESSING = 'processing'
    STATUS_PICKUP_COMPLETED = 'pickup_completed'
    STATUS_DELIVERED = 'delivered'
    STATUS_SEGREGATED = 'segregated'
    STATUS_MISSED = 'missed'

    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_PROCESSING, 'Processing'),
        (STATUS_PICKUP_COMPLETED, 'Pickup Completed'),
        (STATUS_DELIVERED, 'Delivered to Facility'),
        (STATUS_SEGREGATED, 'Segregated'),
        (STATUS_MISSED, 'Missed'),
    ]

    DRIVER_ACCEPTANCE_PENDING = 'pending'
    DRIVER_ACCEPTANCE_ACCEPTED = 'accepted'
    DRIVER_ACCEPTANCE_REJECTED = 'rejected'

    DRIVER_ACCEPTANCE_CHOICES = [
        (DRIVER_ACCEPTANCE_PENDING, 'Pending'),
        (DRIVER_ACCEPTANCE_ACCEPTED, 'Accepted'),
        (DRIVER_ACCEPTANCE_REJECTED, 'Rejected'),
    ]

    PROOF_VERIFICATION_PENDING = 'pending'
    PROOF_VERIFICATION_VERIFIED = 'verified'

    PROOF_VERIFICATION_CHOICES = [
        (PROOF_VERIFICATION_PENDING, 'Pending'),
        (PROOF_VERIFICATION_VERIFIED, 'Verified'),
    ]

    requester = models.ForeignKey(get_user_model(), on_delete=models.CASCADE, related_name='pickup_requests')
    assigned_to = models.ForeignKey(get_user_model(), on_delete=models.SET_NULL, related_name='assigned_pickups', blank=True, null=True)
    waste_type = models.CharField(max_length=100)
    address = models.CharField(max_length=255)
    scheduled_date = models.DateField()
    photo = models.ImageField(upload_to='pickups/', blank=True, null=True)
    proof_photo = models.ImageField(upload_to='pickups/proof/', blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    driver_acceptance = models.CharField(max_length=20, choices=DRIVER_ACCEPTANCE_CHOICES, default=DRIVER_ACCEPTANCE_PENDING)
    proof_verification_status = models.CharField(max_length=20, choices=PROOF_VERIFICATION_CHOICES, default=PROOF_VERIFICATION_PENDING)
    notes = models.TextField(blank=True)
    # Stage 4: disposal / delivery
    disposal_facility = models.ForeignKey(DisposalFacility, on_delete=models.SET_NULL, related_name='pickups', blank=True, null=True)
    delivered_at = models.DateTimeField(blank=True, null=True)
    delivered_by = models.ForeignKey(get_user_model(), on_delete=models.SET_NULL, related_name='deliveries', blank=True, null=True)
    delivery_notes = models.TextField(blank=True)
    # Stage 5: segregation
    segregation_status = models.CharField(max_length=20, choices=[
        ('pending', 'Pending'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
    ], default='pending')
    segregation_facility = models.ForeignKey(DisposalFacility, on_delete=models.SET_NULL, related_name='segregation_pickups', blank=True, null=True)
    segregated_at = models.DateTimeField(blank=True, null=True)
    segregation_notes = models.TextField(blank=True)
    is_recyclable = models.BooleanField(default=False)
    is_compostable = models.BooleanField(default=False)
    is_non_recyclable = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        # Auto-update status when driver is assigned
        if self.assigned_to and self.status == self.STATUS_PENDING:
            self.status = self.STATUS_PROCESSING
        # Auto promote status when proof verified and delivered info present
        if self.disposal_facility and self.delivered_at and self.status == self.STATUS_PICKUP_COMPLETED:
            self.status = self.STATUS_DELIVERED
        if self.segregation_status == 'completed' and self.status == self.STATUS_DELIVERED:
            self.status = self.STATUS_SEGREGATED
        super().save(*args, **kwargs)

    class Meta:
        ordering = ['-created_at']

    def __str__(self) -> str:
        return f'{self.requester} - {self.waste_type} on {self.scheduled_date}'


class Complaint(models.Model):
    STATUS_PENDING = 'pending'
    STATUS_RESOLVED = 'resolved'
    STATUS_DISMISSED = 'dismissed'

    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_RESOLVED, 'Resolved'),
        (STATUS_DISMISSED, 'Dismissed'),
    ]

    user = models.ForeignKey(get_user_model(), on_delete=models.CASCADE, related_name='complaints')
    pickup_request = models.ForeignKey(PickupRequest, on_delete=models.CASCADE, related_name='complaints', blank=True, null=True)
    subject = models.CharField(max_length=200)
    description = models.TextField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    admin_response = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self) -> str:
        return f'Complaint by {self.user.username} - {self.subject}'
