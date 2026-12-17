from django.contrib.auth import get_user_model
from django.core import management
from django.urls import reverse
from model_bakery import baker
from rest_framework.fields import DateTimeField
from rest_framework.test import APITestCase

from apps.cases.models import Case
from apps.homeownerassociation.models import Fase, HomeownerAssociation
from utils.test_utils import get_authenticated_client


class FaseChangeTest(APITestCase):
    def setUp(self):
        management.call_command("flush", verbosity=0, interactive=False)
        super().setUp()
        self.client = get_authenticated_client()
        self.fase_0 = Fase.objects.create(name="Fase 0", position=0)
        self.fase_1 = Fase.objects.create(name="Fase 1", position=1)
        self.hoa = baker.make(HomeownerAssociation)
        self.url = reverse("homeownerassociation-detail", args=[self.hoa.id])

    def patch(self, data):
        response = self.client.patch(self.url, data, format="json")
        self.assertEqual(response.status_code, 200)

    def changed_fases(self):
        return [change.fase for change in self.hoa.fase_changes.all()]

    def test_no_change_without_fase(self):
        self.assertEqual(self.changed_fases(), [])
        data = self.client.get(self.url).data
        self.assertIsNone(data["fase_changed_at"])
        self.assertIsNone(data["fase_changed_by"])

    def test_records_assigning_changing_and_removing(self):
        self.patch({"fase": self.fase_0.id})
        self.patch({"fase": self.fase_1.id})
        self.patch({"fase": None})

        # Newest first
        self.assertEqual(self.changed_fases(), [None, self.fase_1, self.fase_0])

    def test_records_the_user(self):
        self.patch({"fase": self.fase_0.id})

        change = self.hoa.fase_changes.get()
        self.assertIsNotNone(change.changed_by)
        self.assertIsInstance(change.changed_by, get_user_model())

    def test_ignores_a_save_without_a_change_of_fase(self):
        self.patch({"fase": self.fase_0.id})
        self.patch({"fase": self.fase_0.id})
        self.patch({"annotation": "Notitie"})

        self.assertEqual(self.changed_fases(), [self.fase_0])

    def test_ignores_a_fase_that_is_not_saved(self):
        self.hoa.fase = self.fase_0
        self.hoa.save(update_fields=["annotation"])
        self.assertEqual(self.changed_fases(), [])

        self.hoa.save(update_fields=["fase"])
        self.assertEqual(self.changed_fases(), [self.fase_0])

    def test_records_the_fase_of_a_new_hoa(self):
        hoa = baker.make(HomeownerAssociation, fase=self.fase_0)

        self.assertEqual(hoa.fase_changes.get().fase, self.fase_0)

    def test_changed_by_is_empty_without_a_user(self):
        # E.g. a change by a script
        self.hoa.fase = self.fase_0
        self.hoa.save()

        data = self.client.get(self.url).data
        self.assertIsNotNone(data["fase_changed_at"])
        self.assertIsNone(data["fase_changed_by"])

    def test_detail_and_list_contain_the_last_change(self):
        self.patch({"fase": self.fase_0.id})
        self.patch({"fase": self.fase_1.id})
        last_change = self.hoa.fase_changes.first()

        detail = self.client.get(self.url).data
        results = self.client.get(reverse("homeownerassociation-list")).data["results"]

        self.assertEqual(len(results), 1)
        for hoa in (detail, results[0]):
            self.assertEqual(
                hoa["fase_changed_at"],
                DateTimeField().to_representation(last_change.created),
            )

    def test_only_the_detail_contains_who_made_the_last_change(self):
        self.patch({"fase": self.fase_0.id})
        self.patch({"fase": self.fase_1.id})
        last_change = self.hoa.fase_changes.first()
        last_change.changed_by = baker.make(
            get_user_model(),
            email="jan@example.com",
            first_name="Jan",
            last_name="Berg, van den",
        )
        last_change.save()
        baker.make(Case, homeowner_association=self.hoa)

        detail = self.client.get(self.url).data
        results = self.client.get(reverse("homeownerassociation-list")).data["results"]
        cases = self.client.get(reverse("cases-list"), {"expand": "true"}).data
        case_hoa = cases["results"][0]["homeowner_association"]

        # The names as the identity provider gives them
        self.assertEqual(
            detail["fase_changed_by"],
            {
                "first_name": "Jan",
                "last_name": "Berg, van den",
                "email": "jan@example.com",
            },
        )
        self.assertNotIn("fase_changed_by", results[0])
        self.assertIn("fase_changed_at", case_hoa)
        self.assertNotIn("fase_changed_by", case_hoa)

    def test_admin_records_the_user_and_shows_the_history(self):
        user = get_user_model().objects.create_superuser(
            username="admin", email="admin@example.com", password="test"
        )
        self.client.force_login(user)
        url = reverse(
            "admin:homeownerassociation_homeownerassociation_change",
            args=[self.hoa.id],
        )
        response = self.client.post(
            url,
            {
                "name": self.hoa.name,
                "build_year": 1990,
                "number_of_apartments": 5,
                "zip_code": "1000AA",
                "district": baker.make("homeownerassociation.District").id,
                "neighborhood": baker.make("homeownerassociation.Neighborhood").id,
                "wijk": baker.make("homeownerassociation.Wijk").id,
                "fase": self.fase_0.id,
                "contacts-TOTAL_FORMS": 0,
                "contacts-INITIAL_FORMS": 0,
                "fase_changes-TOTAL_FORMS": 0,
                "fase_changes-INITIAL_FORMS": 0,
            },
        )
        self.assertEqual(response.status_code, 302)

        change = self.hoa.fase_changes.get()
        self.assertEqual((change.fase, change.changed_by), (self.fase_0, user))
        self.assertContains(self.client.get(url), "Fasewijzigingen")
