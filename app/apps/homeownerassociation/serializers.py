import re

from apps.homeownerassociation.models import (
    Contact,
    District,
    Fase,
    HomeownerAssociationCommunicationNote,
    HomeownerAssociation,
    Neighborhood,
    Owner,
    Tag,
    Wijk,
)
from django.contrib.auth import get_user_model
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers
from apps.homeownerassociation.utils import validate_csv_file


class NeighborhoodSerializer(serializers.ModelSerializer):
    class Meta:
        model = Neighborhood
        fields = ["id", "name"]


class DistrictSerializer(serializers.ModelSerializer):
    neighborhoods = NeighborhoodSerializer(many=True, read_only=True)

    class Meta:
        model = District
        fields = ["id", "name", "neighborhoods"]
        depth = 1


class WijkSerializer(serializers.ModelSerializer):
    class Meta:
        model = Wijk
        fields = ["id", "name"]
        depth = 1


class FaseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Fase
        fields = ["id", "name", "position", "color"]


class TagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = ["id", "name"]


class OwnerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Owner
        fields = [
            "type",
            "name",
            "number_of_apartments",
        ]
        depth = 1


class HomeownerAssociationSerializer(serializers.ModelSerializer):
    district = serializers.SerializerMethodField()
    neighborhood = serializers.SerializerMethodField()
    wijk = serializers.SerializerMethodField()
    is_small = serializers.BooleanField()
    is_priority_neighborhood = serializers.BooleanField()
    course_participant_count = serializers.ReadOnlyField()
    owners = OwnerSerializer(many=True, required=False)
    letter_count = serializers.ReadOnlyField()
    activationteam_cases_count = serializers.ReadOnlyField()
    advice_cases_count = serializers.ReadOnlyField()
    fase = FaseSerializer(read_only=True)
    fase_changed_at = serializers.DateTimeField(read_only=True, allow_null=True)
    tags = TagSerializer(many=True, read_only=True)

    def get_district(self, obj):
        if not obj.district:
            return None
        return obj.district.name

    def get_neighborhood(self, obj):
        if not obj.neighborhood:
            return None
        return obj.neighborhood.name

    def get_wijk(self, obj):
        if not obj.wijk:
            return None
        return obj.wijk.name

    class Meta:
        model = HomeownerAssociation
        fields = [
            "annotation",
            "beschermd_stadsdorpsgezicht",
            "build_year",
            "contacts",
            "course_participant_count",
            "district",
            "fase",
            "fase_changed_at",
            "id",
            "is_priority_neighborhood",
            "is_small",
            "kvk_nummer",
            "ligt_in_beschermd_gebied",
            "monument_status",
            "name",
            "neighborhood",
            "number_of_apartments",
            "owners",
            "tags",
            "wijk",
            "zip_code",
            "letter_count",
            "advice_cases_count",
            "activationteam_cases_count",
        ]
        depth = 1


class FaseChangedBySerializer(serializers.ModelSerializer):
    class Meta:
        model = get_user_model()
        fields = ["first_name", "last_name", "email"]


class HomeownerAssociationDetailSerializer(HomeownerAssociationSerializer):
    """
    For a single HOA only: who changed the fase is personal data, so it is left
    out of the lists and the cases.
    """

    fase_changed_by = serializers.SerializerMethodField()

    @extend_schema_field(FaseChangedBySerializer(allow_null=True))
    def get_fase_changed_by(self, obj):
        change = obj.fase_changes.select_related("changed_by").first()
        if not change or not change.changed_by:
            return None
        return FaseChangedBySerializer(change.changed_by).data

    class Meta(HomeownerAssociationSerializer.Meta):
        fields = HomeownerAssociationSerializer.Meta.fields + ["fase_changed_by"]


class HomeownerAssociationWithoutContactsSerializer(HomeownerAssociationSerializer):
    class Meta(HomeownerAssociationSerializer.Meta):
        fields = [
            field
            for field in HomeownerAssociationSerializer.Meta.fields
            if field != "contacts"
        ]


class CaseHomeownerAssociationSerializer(serializers.ModelSerializer):
    district = serializers.CharField(source="district.name", read_only=True)
    neighborhood = serializers.CharField(source="neighborhood.name", read_only=True)
    fase = FaseSerializer(read_only=True)
    tags = TagSerializer(many=True, read_only=True)

    class Meta:
        model = HomeownerAssociation
        fields = [
            "id",
            "name",
            "district",
            "neighborhood",
            "number_of_apartments",
            "fase",
            "tags",
        ]


class ContactSerializer(serializers.ModelSerializer):
    class Meta:
        model = Contact
        fields = [
            "id",
            "fullname",
            "email",
            "phone",
            "role",
            "is_primary",
            "course_date",
        ]
        depth = 1


class ContactWriteSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(required=False)
    email = serializers.EmailField(required=True)
    phone = serializers.CharField(required=True, allow_blank=False, max_length=20)
    fullname = serializers.CharField(required=True, allow_blank=False, max_length=255)
    role = serializers.CharField(required=True, allow_blank=False, max_length=255)
    is_primary = serializers.BooleanField(required=False, default=False)
    course_date = serializers.DateField(required=False, allow_null=True)

    class Meta:
        model = Contact
        fields = [
            "id",
            "fullname",
            "email",
            "phone",
            "role",
            "is_primary",
            "course_date",
        ]


class HomeownerAssociationSearchSerializer(serializers.Serializer):
    brkVveStatutaireNaam = serializers.CharField()
    votIdentificatie = serializers.CharField()


class HomeownerAssociationUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = HomeownerAssociation
        fields = ["annotation", "fase", "kvk_nummer", "tags"]

    def validate_kvk_nummer(self, value):
        # Not a validator on the model: numbers from the KVK API are not checked.
        if not value:
            return None
        if not re.fullmatch(r"[0-9]{8}", value):
            raise serializers.ValidationError("Een KVK-nummer bestaat uit 8 cijfers.")
        return value


class ApartmentSerializer(serializers.Serializer):
    straatnaam = serializers.CharField(allow_null=True, required=False)
    huisnummer = serializers.IntegerField(allow_null=True, required=False)
    huisletter = serializers.CharField(allow_null=True, required=False)
    huisnummertoevoeging = serializers.CharField(allow_null=True, required=False)
    postcode = serializers.CharField(allow_null=True, required=False)
    woonplaats = serializers.CharField(allow_null=True, required=False)
    adresseerbaarobject_id = serializers.CharField(allow_null=True, required=False)
    nummeraanduiding_id = serializers.CharField(allow_null=True, required=False)
    eigenaar_type = serializers.CharField(allow_null=True, required=False)
    eigenaar_naam = serializers.CharField(allow_null=True, required=False)


class HomeownerAssociationCommunicationNoteSerializer(serializers.ModelSerializer):
    class Meta:
        model = HomeownerAssociationCommunicationNote
        fields = (
            "id",
            "note",
            "author_name",
            "date",
        )
        read_only_fields = (
            "id",
            "homeowner_association",
            "author",
            "created",
            "updated",
        )


class HomeownerAssociationCommunicationNoteCreateSerializer(
    serializers.ModelSerializer
):
    author = serializers.HiddenField(default=serializers.CurrentUserDefault())

    class Meta:
        model = HomeownerAssociationCommunicationNote
        fields = (
            "id",
            "note",
            "author",
            "author_name",
            "date",
        )
        read_only_fields = ("id", "author")


class HomeownerAssociationCommunicationNoteUpdateSerializer(
    serializers.ModelSerializer
):
    class Meta:
        model = HomeownerAssociationCommunicationNote
        fields = (
            "note",
            "author_name",
            "date",
        )


class RowErrorSerializer(serializers.Serializer):
    """Serializer for individual row errors from CSV imports"""

    row_number = serializers.IntegerField()
    field = serializers.CharField(allow_null=True, required=False)
    message = serializers.CharField()


class FailedRowsDataSerializer(serializers.Serializer):
    """Serializer for failed rows data structure"""

    headers = serializers.ListField(child=serializers.CharField())
    rows = serializers.ListField(
        child=serializers.DictField(child=serializers.CharField(allow_blank=True))
    )


class ImportResultSerializer(serializers.Serializer):
    """Serializer for CSV import results"""

    counts = serializers.DictField(child=serializers.IntegerField(), required=True)
    messages = serializers.ListField(child=serializers.CharField(), allow_empty=True)
    warnings = serializers.ListField(child=serializers.CharField(), allow_empty=True)
    errors = RowErrorSerializer(many=True)
    failed_rows_data = FailedRowsDataSerializer(required=False, allow_null=True)


class LetterImportSerializer(serializers.Serializer):
    """Serializer for letter CSV import requests"""

    file = serializers.FileField(required=True)
    date = serializers.DateTimeField(required=True)
    description = serializers.CharField(required=True, allow_blank=False)
    author_name = serializers.CharField(required=True, allow_blank=False)

    def validate_file(self, value):
        return validate_csv_file(value)


class CourseParticipantImportSerializer(serializers.Serializer):
    """Serializer for course participant CSV import requests"""

    file = serializers.FileField(required=True)

    def validate_file(self, value):
        return validate_csv_file(value)


class SubsidyItemSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    dossiernummer = serializers.CharField()
    aanvrager = serializers.CharField()
    regelingnaam = serializers.CharField()
    beleidsterrein = serializers.CharField(allow_null=True, required=False)
    organisatieonderdeel = serializers.CharField(allow_null=True, required=False)
    projectnaam = serializers.CharField(allow_null=True, required=False)
    typePeriodiciteit = serializers.CharField(allow_null=True, required=False)
    bedragAangevraagd = serializers.DecimalField(
        max_digits=12, decimal_places=2, allow_null=True, required=False
    )
    bedragVerleend = serializers.DecimalField(
        max_digits=12, decimal_places=2, allow_null=True, required=False
    )
    publicatiedatumVerleningsbesluit = serializers.DateField(
        allow_null=True, required=False
    )
    bedragVastgesteld = serializers.DecimalField(
        max_digits=12, decimal_places=2, allow_null=True, required=False
    )
    publicatiedatumVaststellingsbesluit = serializers.DateField(
        allow_null=True, required=False
    )
    subsidiejaar = serializers.IntegerField(allow_null=True, required=False)
    datumOverzicht = serializers.DateField(allow_null=True, required=False)
