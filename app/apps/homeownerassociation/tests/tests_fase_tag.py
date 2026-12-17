from django.core import management
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from model_bakery import baker
from rest_framework.test import APITestCase

from apps.cases.models import Case
from apps.homeownerassociation.models import Fase, HomeownerAssociation, Tag
from apps.workflow.models import CaseUserTask, CaseWorkflow
from utils.test_utils import get_authenticated_client


class FaseTagTest(APITestCase):
    def setUp(self):
        management.call_command("flush", verbosity=0, interactive=False)
        super().setUp()
        self.client = get_authenticated_client()

        self.fase_1 = Fase.objects.create(name="Fase 1", position=1)
        self.fase_0 = Fase.objects.create(name="Fase 0", position=0)
        self.tag_b = Tag.objects.create(name="B")
        self.tag_a = Tag.objects.create(name="A")

        # HOA with fase 0 and both tags, HOA with fase 1 and tag A, HOA without either
        self.hoa_1 = baker.make(HomeownerAssociation, fase=self.fase_0)
        self.hoa_1.tags.set([self.tag_a, self.tag_b])
        self.hoa_2 = baker.make(HomeownerAssociation, fase=self.fase_1)
        self.hoa_2.tags.set([self.tag_a])
        self.hoa_3 = baker.make(HomeownerAssociation)

    def ids(self, response):
        return sorted(item["id"] for item in response.data["results"])

    def test_list_fases_sorted_by_position(self):
        response = self.client.get(reverse("fases-list"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual([f["name"] for f in response.data], ["Fase 0", "Fase 1"])
        self.assertEqual(set(response.data[0]), {"id", "name", "position", "color"})
        self.assertEqual(response.data[0]["color"], "green")

    def test_list_tags_sorted_by_name(self):
        response = self.client.get(reverse("tags-list"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual([t["name"] for t in response.data], ["A", "B"])

    def test_hoa_detail_contains_fase_and_tags(self):
        url = reverse("homeownerassociation-detail", args=[self.hoa_1.id])
        response = self.client.get(url)
        self.assertEqual(response.data["fase"]["name"], "Fase 0")
        self.assertEqual([t["name"] for t in response.data["tags"]], ["A", "B"])

    def test_patch_fase_and_tags(self):
        url = reverse("homeownerassociation-detail", args=[self.hoa_3.id])
        response = self.client.patch(
            url, {"fase": self.fase_1.id, "tags": [self.tag_b.id]}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.hoa_3.refresh_from_db()
        self.assertEqual(self.hoa_3.fase, self.fase_1)
        self.assertEqual(list(self.hoa_3.tags.all()), [self.tag_b])

        response = self.client.patch(url, {"fase": None, "tags": []}, format="json")
        self.assertEqual(response.status_code, 200)
        self.hoa_3.refresh_from_db()
        self.assertIsNone(self.hoa_3.fase)
        self.assertEqual(self.hoa_3.tags.count(), 0)

    def test_filter_hoas(self):
        url = reverse("homeownerassociation-list")
        response = self.client.get(url, {"fase": [self.fase_0.id, self.fase_1.id]})
        self.assertEqual(self.ids(response), [self.hoa_1.id, self.hoa_2.id])

        # One or more matching tags, each HOA only once
        response = self.client.get(url, {"tag": [self.tag_a.id, self.tag_b.id]})
        self.assertEqual(self.ids(response), [self.hoa_1.id, self.hoa_2.id])

        response = self.client.get(url, {"tag": self.tag_b.id})
        self.assertEqual(self.ids(response), [self.hoa_1.id])

    def test_filter_cases(self):
        case_1 = baker.make(Case, homeowner_association=self.hoa_1)
        case_2 = baker.make(Case, homeowner_association=self.hoa_2)
        baker.make(Case, homeowner_association=self.hoa_3)
        url = reverse("cases-list")

        response = self.client.get(url, {"fase": self.fase_1.id})
        self.assertEqual(self.ids(response), [case_2.id])

        response = self.client.get(url, {"tag": [self.tag_a.id, self.tag_b.id]})
        self.assertEqual(self.ids(response), [case_1.id, case_2.id])
        hoa = response.data["results"][0]["homeowner_association"]
        self.assertIn("fase", hoa)
        self.assertIn("tags", hoa)

    def test_hoa_cases_query_count_does_not_grow(self):
        url = reverse("homeownerassociation-cases", args=[self.hoa_1.id])
        baker.make(Case, homeowner_association=self.hoa_1)
        with CaptureQueriesContext(connection) as one_case:
            self.client.get(url)

        baker.make(Case, homeowner_association=self.hoa_1, _quantity=5)
        with CaptureQueriesContext(connection) as six_cases:
            response = self.client.get(url)

        self.assertEqual(len(response.data), 6)
        self.assertEqual(len(six_cases), len(one_case))

    def make_task(self, hoa):
        case = baker.make(Case, homeowner_association=hoa)
        workflow = baker.make(
            CaseWorkflow, case=case, completed=False, workflow_type="sub_workflow"
        )
        return baker.make(CaseUserTask, case=case, workflow=workflow, completed=False)

    def test_filter_tasks(self):
        task_1 = self.make_task(self.hoa_1)
        self.make_task(self.hoa_3)
        url = reverse("tasks-list")

        response = self.client.get(url, {"fase": self.fase_0.id})
        self.assertEqual(self.ids(response), [task_1.id])

        response = self.client.get(url, {"tag": [self.tag_a.id, self.tag_b.id]})
        self.assertEqual(self.ids(response), [task_1.id])
