"""
NetBox Custom Script: Device Onboarding Automation
Triggered automatically by a NetBox Event Rule (or run manually in the GUI).
Adds an 'event-automated' tag and a journal entry to the target device.
"""
from django.contrib.contenttypes.models import ContentType
from dcim.models import Device
from extras.choices import JournalEntryKindChoices
from extras.models import JournalEntry, Tag
from extras.scripts import ObjectVar, Script


class DeviceOnboardingTagAndJournal(Script):
    class Meta:
        name = "Device Onboarding Tag & Journal"
        description = (
            "Automatically tags a device with 'event-automated' and adds an audit "
            "journal entry when triggered by a NetBox Event Rule."
        )
        commit_default = True

    device = ObjectVar(
        model=Device,
        required=False,
        description="Optional device when running manually (Event Rules pass object data automatically).",
    )

    def run(self, data, commit):
        # Event Rules pass the serialized object dict in `data`; manual runs pass `data['device']`.
        device = data.get("device")
        if device is None:
            dev_id = data.get("id")
            dev_name = data.get("name")
            if dev_id:
                device = Device.objects.filter(pk=dev_id).first()
            elif dev_name:
                device = Device.objects.filter(name=dev_name).first()

        if device is None:
            self.log_failure(f"Could not resolve target Device from event data keys: {list(data.keys())}")
            return "No device found"

        self.log_info(f"Processing device '{device.name}' (site: {device.site.name}, status: {device.status})")

        tag, created = Tag.objects.get_or_create(
            slug="event-automated",
            defaults={
                "name": "event-automated",
                "color": "009688",
                "description": "Applied automatically by NetBox Event Rule custom script",
            },
        )
        if created:
            self.log_info("Created missing tag 'event-automated'")

        if not device.tags.filter(pk=tag.pk).exists():
            device.tags.add(tag)
            self.log_success(f"Attached tag 'event-automated' to {device.name}")
        else:
            self.log_info(f"Tag 'event-automated' already present on {device.name}")

        note = (
            f"Event Rule automation completed for {device.name} "
            f"(site={device.site.name}, role={device.role.name}, status={device.status})."
        )
        JournalEntry.objects.create(
            assigned_object_type=ContentType.objects.get_for_model(Device),
            assigned_object_id=device.pk,
            kind=JournalEntryKindChoices.KIND_SUCCESS,
            comments=note,
        )
        self.log_success(f"Added journal entry to {device.name}: {note}")
        return f"Tagged and logged journal entry for {device.name}"
