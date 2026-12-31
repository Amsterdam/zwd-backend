from django.db import models, transaction
from django.conf import settings
from apps.homeownerassociation.utils import hoa_with_counts
from clients.kvk_client import KvkClient
from clients.dso_client import DsoClient
from collections import Counter


class District(models.Model):
    name = models.CharField(max_length=255, unique=True)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = "Stadsdeel"
        verbose_name_plural = "Stadsdelen"
        ordering = ["name"]


class Neighborhood(models.Model):
    name = models.CharField(max_length=255)
    district = models.ForeignKey(
        District, related_name="neighborhoods", on_delete=models.DO_NOTHING
    )
    priority_neighborhood = models.BooleanField(default=False)

    def __str__(self):
        return self.name

    class Meta:
        unique_together = ("name", "district")
        verbose_name = "Buurt"
        verbose_name_plural = "Buurten"
        ordering = ["name"]


class Wijk(models.Model):
    name = models.CharField(max_length=255)
    neighborhood = models.ForeignKey(
        Neighborhood, related_name="wijken", on_delete=models.DO_NOTHING
    )

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = "Wijk"
        verbose_name_plural = "Wijken"
        ordering = ["name"]


class Fase(models.Model):
    class Color(models.TextChoices):
        # The badge colors of the Amsterdam Design System. Green is its default.
        AZURE = "azure", "Blauw"
        GREEN = "green", "Donkergroen"
        LIME = "lime", "Lichtgroen"
        MAGENTA = "magenta", "Magenta"
        ORANGE = "orange", "Oranje"
        PURPLE = "purple", "Paars"
        RED = "red", "Rood"
        YELLOW = "yellow", "Geel"

    name = models.CharField(max_length=255, unique=True)
    position = models.PositiveIntegerField(default=0)
    color = models.CharField(max_length=20, choices=Color.choices, default=Color.GREEN)

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = "Fase"
        verbose_name_plural = "Fases"
        ordering = ["position"]


class Tag(models.Model):
    name = models.CharField(max_length=255, unique=True)

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = "Tag"
        verbose_name_plural = "Tags"
        ordering = ["name"]


class HomeownerAssociation(models.Model):
    name = models.CharField(max_length=255, unique=True)
    build_year = models.IntegerField()
    number_of_apartments = models.IntegerField()
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)
    zip_code = models.CharField(max_length=255, null=True)
    district = models.ForeignKey(
        District,
        related_name="homeowner_associations",
        on_delete=models.DO_NOTHING,
        null=True,
    )
    neighborhood = models.ForeignKey(
        Neighborhood,
        related_name="homeowner_associations",
        on_delete=models.DO_NOTHING,
        null=True,
    )
    wijk = models.ForeignKey(
        Wijk,
        related_name="homeowner_associations",
        on_delete=models.DO_NOTHING,
        null=True,
    )
    monument_status = models.CharField(max_length=255, null=True, blank=True)
    ligt_in_beschermd_gebied = models.CharField(max_length=255, null=True, blank=True)
    beschermd_stadsdorpsgezicht = models.CharField(
        max_length=255, null=True, blank=True
    )
    kvk_nummer = models.CharField(max_length=255, null=True, blank=True)
    annotation = models.TextField(null=True, blank=True)
    fase = models.ForeignKey(
        Fase,
        related_name="homeowner_associations",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
    )
    tags = models.ManyToManyField(
        Tag, related_name="homeowner_associations", blank=True
    )

    # Not a field: set this before save() to record who changed the fase.
    fase_change_user = None

    def save(self, *args, **kwargs):
        """
        Records a change of the fase, whether it comes from the API or the admin.
        """
        update_fields = kwargs.get("update_fields")
        if update_fields is not None and not {"fase", "fase_id"} & set(update_fields):
            return super().save(*args, **kwargs)

        with transaction.atomic():
            previous_fase_id = (
                HomeownerAssociation.objects.select_for_update()
                .filter(pk=self.pk)
                .values_list("fase_id", flat=True)
                .first()
            )
            super().save(*args, **kwargs)
            if self.fase_id != previous_fase_id:
                HomeownerAssociationFaseChange.objects.create(
                    homeowner_association=self,
                    fase_id=self.fase_id,
                    changed_by=self.fase_change_user,
                )

    @property
    def is_small(self):
        return self.number_of_apartments <= 12

    def __str__(self):
        return self.name

    def get_or_create_hoa_by_bag_id(self, bag_id):
        client = DsoClient()
        hoa_name = client.get_hoa_name_by_bag_id(bag_id)
        existing_hoa = hoa_with_counts().filter(name=hoa_name).first()
        if existing_hoa:
            return existing_hoa

        data = self._get_hoa_data(hoa_name)

        with transaction.atomic():
            model = HomeownerAssociation.objects.create(
                name=data["hoa_name"],
                build_year=data["build_year"],
                number_of_apartments=data["number_of_apartments"],
                district=data["district"],
                neighborhood=data["neighborhood"],
                wijk=data["wijk"],
                zip_code=data["zip_code"],
                monument_status=data["monument_status"],
                ligt_in_beschermd_gebied=data["ligt_in_beschermd_gebied"],
                beschermd_stadsdorpsgezicht=data["beschermd_stadsdorpsgezicht"],
                kvk_nummer=data["kvk_nummer"],
            )
            self._create_ownerships(data["response"], model)
            model = hoa_with_counts().get(
                pk=model.pk
            )  # Re-fetch to include annotated fields
            return model

    def update_hoa_admin(self, hoa_name):
        data = self._get_hoa_data(hoa_name)

        self.build_year = data["build_year"]
        self.zip_code = data["zip_code"]
        self.monument_status = data["monument_status"]
        self.ligt_in_beschermd_gebied = data["ligt_in_beschermd_gebied"]
        self.beschermd_stadsdorpsgezicht = data["beschermd_stadsdorpsgezicht"]
        self.number_of_apartments = data["number_of_apartments"]
        self.district = data["district"]
        self.neighborhood = data["neighborhood"]
        self.wijk = data["wijk"]
        # An existing number may have been corrected by a user.
        if not self.kvk_nummer:
            self.kvk_nummer = data["kvk_nummer"]

        self.save()
        self._create_ownerships(data["response"], self)

    def update_kvk_nummer(self, hoa_name):
        """
        Looks up the KVK number, only when there is none: an existing number may
        have been corrected by a user. Returns whether a number was filled in.
        """
        if self.kvk_nummer:
            return False
        kvk_nummer = self._get_kvk_nummer(hoa_name)
        if not kvk_nummer:
            return False
        self.kvk_nummer = kvk_nummer
        self.save()
        return True

    def _get_hoa_data(self, hoa_name):
        client = DsoClient()
        distinct_hoa_response = client.get_hoa_by_name(hoa_name)
        district, neighborhood, wijk = self._get_district_and_neighborhood_and_wijk(
            distinct_hoa_response
        )
        kvk_nummer = self._get_kvk_nummer(hoa_name)

        return {
            "beschermd_stadsdorpsgezicht": distinct_hoa_response[0].get(
                "bsdBeschermdStadsdorpsgezicht"
            ),
            "build_year": distinct_hoa_response[0].get("pndOorspronkelijkBouwjaar"),
            "district": district,
            "hoa_name": hoa_name,
            "kvk_nummer": kvk_nummer,
            "ligt_in_beschermd_gebied": distinct_hoa_response[0].get(
                "bsdLigtInBeschermdGebied"
            ),
            "monument_status": distinct_hoa_response[0].get("mntMonumentstatus"),
            "neighborhood": neighborhood,
            "number_of_apartments": len(distinct_hoa_response),
            "response": distinct_hoa_response,
            "wijk": wijk,
            "zip_code": distinct_hoa_response[0].get("postcode"),
        }

    def _get_kvk_nummer(self, hoa_name):
        kvk_client = KvkClient()
        return kvk_client.search_kvk_by_hoa_name(hoa_name)

    def _get_district_and_neighborhood_and_wijk(self, distinct_hoa_response):
        district, created = District.objects.get_or_create(
            name=distinct_hoa_response[0].get("gbdSdlNaam", "Onbekend")
        )
        neighborhood, created = Neighborhood.objects.get_or_create(
            name=distinct_hoa_response[0].get("gbdBrtNaam", "Onbekend"),
            district=district,
        )
        wijk, created = Wijk.objects.get_or_create(
            name=distinct_hoa_response[0].get("gbdWijkNaam", "Onbekend"),
            neighborhood=neighborhood,
        )
        return district, neighborhood, wijk

    def _create_ownerships(self, hoa_response, hoa_obj):
        ownership_counts = Counter(
            (address.get("eigCategorieEigenaar"), address.get("brkStatutaireNaam"))
            for address in hoa_response
            if "eigCategorieEigenaar" in address and "brkStatutaireNaam" in address
        )

        for (owner_type, owner_name), count in ownership_counts.items():
            owner, created = Owner.objects.get_or_create(
                type=owner_type if owner_type is not None else "Onbekend",
                name=owner_name if owner_name is not None else "Onbekend",
                homeowner_association=hoa_obj,
                number_of_apartments=count,
            )

            if not created:
                owner.number_of_apartments = count
                owner.save()


class HomeownerAssociationFaseChange(models.Model):
    homeowner_association = models.ForeignKey(
        HomeownerAssociation,
        related_name="fase_changes",
        on_delete=models.CASCADE,
    )
    # Empty when the fase was removed
    fase = models.ForeignKey(
        Fase,
        related_name="changes",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
    )
    # Empty when the change was not made by a user (e.g. a script)
    changed_by = models.ForeignKey(
        to=settings.AUTH_USER_MODEL,
        related_name="homeownerassociation_fase_changes",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    created = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.homeowner_association_id}: {self.fase or 'Geen fase'}"

    class Meta:
        verbose_name = "Fasewijziging"
        verbose_name_plural = "Fasewijzigingen"
        ordering = ["-created", "-id"]


class Contact(models.Model):
    homeowner_association = models.ForeignKey(
        HomeownerAssociation,
        related_name="contacts",
        on_delete=models.CASCADE,
    )
    email = models.EmailField()
    phone = models.CharField(max_length=20)
    fullname = models.CharField(max_length=255)
    role = models.CharField(max_length=255)
    is_primary = models.BooleanField(default=False)
    course_date = models.DateField(null=True, blank=True)

    def __str__(self):
        return self.email

    def process_contacts(homeowner_association, contacts):
        """
        Creates or updates contacts based on optional id.
        This means contacts can be created even if the email address already exists for another contact.
        This way we're not implicitly updating existing contacts (e.g. during case creation), and leave it
        up to the user to update or remove potential duplicates.
        """
        for contact in contacts:
            id = contact.get("id")
            contact_data = {
                "fullname": contact.get("fullname"),
                "email": contact.get("email"),
                "phone": contact.get("phone"),
                "role": contact.get("role"),
                "is_primary": contact.get("is_primary", False),
                "course_date": contact.get("course_date"),
                "homeowner_association": homeowner_association,
            }
            existing_contact, created = Contact.objects.get_or_create(
                id=id,
                defaults=contact_data,
            )
            if not created:
                for key, value in contact_data.items():
                    setattr(existing_contact, key, value)
                existing_contact.save()

    class Meta:
        ordering = ["email"]


class Owner(models.Model):
    type = models.CharField(max_length=255)
    name = models.CharField(max_length=255, null=True)
    number_of_apartments = models.IntegerField()
    homeowner_association = models.ForeignKey(
        HomeownerAssociation, related_name="owners", on_delete=models.DO_NOTHING
    )


class HomeownerAssociationCommunicationNote(models.Model):
    homeowner_association = models.ForeignKey(
        HomeownerAssociation,
        on_delete=models.CASCADE,
        related_name="communication_notes",
    )
    note = models.TextField()
    author = models.ForeignKey(
        to=settings.AUTH_USER_MODEL,
        related_name="homeownerassociation_communication_note_author",
        on_delete=models.PROTECT,
        null=True,
    )
    author_name = models.CharField(max_length=255, blank=True)
    date = models.DateTimeField(null=True, blank=True)
    is_imported = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    def __str__(self):
        return (
            f"HomeownerAssociationCommunicationNote: hoa={self.homeowner_association_id} "
            + f"by={self.author_name or (str(self.author.get_full_name().strip()) if self.author else 'Unknown')}"
        )

    def save(self, *args, **kwargs):
        is_create = self.pk is None

        # On create populate `author_name` from `author` if not explicitly provided
        if is_create and not self.author_name and self.author:
            self.author_name = str(self.author.get_full_name().strip())

        result = super().save(*args, **kwargs)

        # On create ensure `date` defaults to `created`
        if is_create and self.date is None and self.created is not None:
            self.date = self.created
            super(HomeownerAssociationCommunicationNote, self).save(
                update_fields=["date"]
            )

        return result

    class Meta:
        db_table = "homeownerassociation_communicationnote"
        ordering = ["-date"]
        verbose_name = "Communication note"
        verbose_name_plural = "Communication notes"
