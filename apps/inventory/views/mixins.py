from apps.accounts.views.nav import shell_context
from apps.inventory.services.property_context import get_active_property


class PropertyShellMixin:
    """Attach Bedlu shell context to inventory views."""

    active_nav_id = "rooms"
    page_subtitle = ""

    def get_property(self):
        return get_active_property(self.request)

    def get_shell_context(self, page_title):
        return shell_context(
            self.request,
            property=self.get_property(),
            active_id=self.active_nav_id,
            page_title=page_title,
            page_subtitle=self.page_subtitle,
        )