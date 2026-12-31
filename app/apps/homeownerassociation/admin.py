from django.contrib import admin

from apps.homeownerassociation.models import (
    HomeownerAssociation,
    Contact,
    Fase,
    HomeownerAssociationCommunicationNote,
    HomeownerAssociationFaseChange,
    Tag,
    Neighborhood,
    Owner,
    District,
    Wijk,
)


@admin.action(description="Delete owners and update HOA")
def update_hoa(modeladmin, request, queryset):
    for hoa in queryset:
        hoa.owners.all().delete()
        hoa.update_hoa_admin(hoa.name)


@admin.action(description="Update kvk-nummer (only when empty)")
def update_kvk_number(modeladmin, request, queryset):
    results = [hoa.update_kvk_nummer(hoa.name) for hoa in queryset]
    modeladmin.message_user(
        request,
        f"{sum(results)} of {len(results)} kvk-nummers filled in. "
        "Existing numbers are not changed.",
    )


class ContactInline(admin.TabularInline):
    model = Contact
    extra = 1
    verbose_name = "Contact"
    verbose_name_plural = "Contacts"
    autocomplete_fields = ["homeowner_association"]


class FaseChangeInline(admin.TabularInline):
    model = HomeownerAssociationFaseChange
    extra = 0
    fields = ("created", "fase", "changed_by")
    readonly_fields = fields

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("fase", "changed_by")

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(HomeownerAssociation)
class HomeownerAssociationAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "name",
        "build_year",
        "number_of_apartments",
        "kvk_nummer",
        "fase",
        "created",
        "updated",
    )
    search_fields = ("id", "name")
    list_filter = ("fase", "tags")
    filter_horizontal = ("tags",)
    inlines = [ContactInline, FaseChangeInline]
    actions = [update_hoa, update_kvk_number]

    def save_model(self, request, obj, form, change):
        obj.fase_change_user = request.user
        super().save_model(request, obj, form, change)


@admin.register(Fase)
class FaseAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "position", "color")
    list_editable = ("name", "position", "color")


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    list_display = ("id", "name")
    search_fields = ("name",)


@admin.register(Contact)
class ContactAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "email",
        "fullname",
        "phone",
        "role",
        "is_primary",
        "homeowner_association",
    )
    search_fields = ("id", "email", "fullname", "phone", "role")
    autocomplete_fields = ["homeowner_association"]


@admin.register(Owner)
class OwnerAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "get_homeowner_association_name",
        "type",
        "name",
        "number_of_apartments",
    )
    search_fields = (
        "id",
        "type",
        "name",
        "number_of_apartments",
        "homeowner_association__name",
    )
    autocomplete_fields = ["homeowner_association"]

    def get_homeowner_association_name(self, obj):
        return obj.homeowner_association.name

    get_homeowner_association_name.short_description = "Homeowner Association"


@admin.register(District)
class DistrictAdmin(admin.ModelAdmin):
    list_display = ("id", "name")
    search_fields = ("id", "name")


@admin.register(Neighborhood)
class NeighborhoodAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "district", "priority_neighborhood")
    search_fields = ("id", "name", "district__name")


@admin.register(Wijk)
class WijkAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "neighborhood")
    search_fields = ("id", "name", "neighborhood__name")


@admin.register(HomeownerAssociationCommunicationNote)
class HomeownerAssociationCommunicationNoteAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "homeowner_association",
        "get_note_preview",
        "author_name",
        "date",
        "is_imported",
    )
    search_fields = (
        "homeowner_association__id",
        "homeowner_association__name",
        "note",
        "author_name",
    )
    autocomplete_fields = ["homeowner_association"]
    exclude = ("author",)
    readonly_fields = ("created", "updated", "is_imported")

    def get_note_preview(self, obj):
        if obj.note:
            max_length = 50
            if len(obj.note) <= max_length:
                return obj.note
            return obj.note[:max_length] + "..."
        return "-"

    get_note_preview.short_description = "Note"
