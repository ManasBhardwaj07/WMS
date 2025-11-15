from django.db.models.signals import pre_save, post_save
from django.dispatch import receiver
from .models import PickupRequest


@receiver(pre_save, sender=PickupRequest)
def update_pickup_status_on_assignment(sender, instance, **kwargs):
    """Signal to ensure status updates when driver is assigned"""
    if instance.pk:  # Only for existing instances
        try:
            old_instance = PickupRequest.objects.get(pk=instance.pk)
            # If assigned_to changed from None/other to a driver
            if instance.assigned_to and old_instance.assigned_to != instance.assigned_to:
                # Update status if it was pending
                if instance.status == PickupRequest.STATUS_PENDING:
                    instance.status = PickupRequest.STATUS_PROCESSING
                # Reset driver acceptance
                instance.driver_acceptance = PickupRequest.DRIVER_ACCEPTANCE_PENDING
        except PickupRequest.DoesNotExist:
            # New instance, let model save handle it
            pass

