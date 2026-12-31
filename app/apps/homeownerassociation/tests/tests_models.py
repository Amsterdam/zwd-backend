from datetime import date
from django.test import TestCase
from django.forms import modelform_factory
from unittest.mock import patch


from apps.homeownerassociation.utils import hoa_with_counts
from apps.homeownerassociation.models import (
    Contact,
    HomeownerAssociation,
    Neighborhood,
    Owner,
)
from model_bakery import baker


class HomeownerAssociationModelTest(TestCase):
    def test_optional_protection_fields_are_not_required_in_model_form(self):
        form_class = modelform_factory(HomeownerAssociation, fields="__all__")
        form = form_class()

        self.assertFalse(form.fields["monument_status"].required)
        self.assertFalse(form.fields["ligt_in_beschermd_gebied"].required)
        self.assertFalse(form.fields["beschermd_stadsdorpsgezicht"].required)

    @patch("apps.homeownerassociation.models.KvkClient")
    def test_update_kvk_nummer_only_fills_in_an_empty_number(self, MockKvkClient):
        search = MockKvkClient.return_value.search_kvk_by_hoa_name
        for current, found, expected, is_filled_in in [
            (None, "87654321", "87654321", True),
            ("", "87654321", "87654321", True),
            ("12345678", "87654321", "12345678", False),
            (None, None, None, False),
        ]:
            with self.subTest(current=current, found=found):
                search.return_value = found
                hoa = baker.make(HomeownerAssociation, kvk_nummer=current)

                self.assertEqual(hoa.update_kvk_nummer(hoa.name), is_filled_in)
                hoa.refresh_from_db()
                self.assertEqual(hoa.kvk_nummer, expected)

    @patch("apps.homeownerassociation.models.KvkClient")
    @patch("apps.homeownerassociation.models.DsoClient")
    def test_update_hoa_admin_only_fills_in_an_empty_kvk_nummer(
        self, MockDsoClient, MockKvkClient
    ):
        MockDsoClient.return_value.get_hoa_by_name.return_value = [
            {"pndOorspronkelijkBouwjaar": 2010, "votIdentificatie": "123"},
        ]
        for current, found, expected in [
            (None, "87654321", "87654321"),
            ("12345678", "87654321", "12345678"),
            ("12345678", None, "12345678"),
        ]:
            with self.subTest(current=current, found=found):
                search = MockKvkClient.return_value.search_kvk_by_hoa_name
                search.return_value = found
                hoa = baker.make(HomeownerAssociation, kvk_nummer=current)

                hoa.update_hoa_admin(hoa.name)
                hoa.refresh_from_db()
                self.assertEqual(hoa.kvk_nummer, expected)
                # The rest is updated.
                self.assertEqual(hoa.build_year, 2010)

    @patch("apps.homeownerassociation.models.DsoClient")
    def test_get_or_create_hoa_by_bag_id_new_hoa(self, MockDsoClient):
        # Mock the DsoClient and its methods
        mock_client = MockDsoClient.return_value
        mock_client.get_hoa_name_by_bag_id.return_value = "New HOA"
        mock_client.get_hoa_by_name.return_value = [
            {"pndOorspronkelijkBouwjaar": 2010, "votIdentificatie": "123"},
        ]

        # Call the method
        result = HomeownerAssociation().get_or_create_hoa_by_bag_id("some_bag_id")
        # Assert a new HOA is created
        self.assertIsInstance(result, HomeownerAssociation)
        self.assertEqual(result.name, "New HOA")
        self.assertEqual(result.build_year, 2010)
        self.assertEqual(result.number_of_apartments, 1)
        mock_client.get_hoa_name_by_bag_id.assert_called_once_with("some_bag_id")
        mock_client.get_hoa_by_name.assert_called_once_with("New HOA")

    @patch("apps.homeownerassociation.models.DsoClient")
    def test_get_or_create_hoa_by_bag_id_new_creates_owners(self, MockDsoClient):
        mock_client = MockDsoClient.return_value
        mock_client.get_hoa_name_by_bag_id.return_value = "HOA"
        mock_client.get_hoa_by_name.return_value = [
            {
                "pndOorspronkelijkBouwjaar": 2010,
                "votIdentificatie": "333",
                "eigCategorieEigenaar": "Corporatie",
                "brkStatutaireNaam": "Corpo1",
            },
            {
                "pndOorspronkelijkBouwjaar": 2010,
                "votIdentificatie": "444",
                "eigCategorieEigenaar": "Particulier",
                "brkStatutaireNaam": "John Doe",
            },
            {
                "pndOorspronkelijkBouwjaar": 2010,
                "votIdentificatie": "555",
                "eigCategorieEigenaar": "Corporatie",
                "brkStatutaireNaam": "Corpo1",
            },
            {
                "pndOorspronkelijkBouwjaar": 2010,
                "votIdentificatie": "666",
                "eigCategorieEigenaar": "Particulier",
                "brkStatutaireNaam": "Jane Smith",
            },
            {
                "pndOorspronkelijkBouwjaar": 2010,
                "votIdentificatie": "777",
                "eigCategorieEigenaar": "Corporatie",
                "brkStatutaireNaam": "AnotherCorp",
            },
        ]
        result = HomeownerAssociation().get_or_create_hoa_by_bag_id("unique_id")

        owners = result.owners.all()
        self.assertEqual(owners.count(), 4)

        picobello = owners.filter(name="Corpo1").first()
        self.assertEqual(picobello.type, "Corporatie")
        self.assertEqual(picobello.number_of_apartments, 2)

        john_doe = owners.filter(name="John Doe").first()
        self.assertEqual(john_doe.type, "Particulier")
        self.assertEqual(john_doe.number_of_apartments, 1)

        jane_smith = owners.filter(name="Jane Smith").first()
        self.assertEqual(jane_smith.type, "Particulier")
        self.assertEqual(jane_smith.number_of_apartments, 1)

        another_corp = owners.filter(name="AnotherCorp").first()
        self.assertEqual(another_corp.type, "Corporatie")
        self.assertEqual(another_corp.number_of_apartments, 1)

    @patch("apps.homeownerassociation.models.DsoClient")
    def test_get_or_create_hoa_by_bag_id_creates_district_and_neighbordhood(
        self, MockDsoClient
    ):
        mock_client = MockDsoClient.return_value
        mock_client.get_hoa_name_by_bag_id.return_value = "HOA"
        mock_client.get_hoa_by_name.return_value = [
            {
                "pndOorspronkelijkBouwjaar": 2010,
                "votIdentificatie": "333",
                "gbdSdlNaam": "District1",
                "gbdBrtNaam": "Neighborhood1",
            },
        ]
        result = HomeownerAssociation().get_or_create_hoa_by_bag_id("unique_id")
        self.assertIsInstance(result, HomeownerAssociation)
        self.assertEqual(result.district.name, "District1")
        self.assertEqual(result.neighborhood.name, "Neighborhood1")
        self.assertEqual(result.district.neighborhoods.count(), 1)
        self.assertEqual(result.neighborhood.homeowner_associations.count(), 1)

    @patch("apps.homeownerassociation.models.DsoClient")
    def test_get_or_create_hoa_by_bag_id_returns_annotated_instance(
        self, MockDsoClient
    ):
        mock_client = MockDsoClient.return_value
        mock_client.get_hoa_name_by_bag_id.return_value = "HOA"
        mock_client.get_hoa_by_name.return_value = [
            {
                "pndOorspronkelijkBouwjaar": 2010,
                "votIdentificatie": "333",
                "eigCategorieEigenaar": "Corporatie",
                "brkStatutaireNaam": "Corpo1",
            },
            {
                "pndOorspronkelijkBouwjaar": 2010,
                "votIdentificatie": "444",
                "eigCategorieEigenaar": "Particulier",
                "brkStatutaireNaam": "John Doe",
            },
        ]

        result = HomeownerAssociation().get_or_create_hoa_by_bag_id("unique_id")

        self.assertIsNotNone(result.pk)
        self.assertIn("course_participant_count", result.__dict__)
        self.assertIn("letter_count", result.__dict__)
        self.assertIn("advice_cases_count", result.__dict__)
        self.assertIn("activationteam_cases_count", result.__dict__)

        self.assertEqual(result.course_participant_count, 0)
        self.assertEqual(result.letter_count, 0)
        self.assertEqual(result.advice_cases_count, 0)
        self.assertEqual(result.activationteam_cases_count, 0)

        self.assertTrue(result.has_major_shareholder)

    def test_is_small(
        self,
    ):
        hoa = baker.make(HomeownerAssociation, number_of_apartments=12)
        self.assertTrue(hoa.is_small)
        hoa = baker.make(HomeownerAssociation, number_of_apartments=13)
        self.assertFalse(hoa.is_small)

    def test_has_major_shareholder(self):
        hoa = baker.make(HomeownerAssociation, number_of_apartments=12)
        baker.make(
            Owner, homeowner_association=hoa, number_of_apartments=3, type="Corporatie"
        )

        hoa = hoa_with_counts().get(pk=hoa.pk)
        self.assertTrue(hoa.has_major_shareholder)

        hoa = baker.make(HomeownerAssociation, number_of_apartments=12)
        baker.make(
            Owner, homeowner_association=hoa, number_of_apartments=2, type="Corporatie"
        )

        hoa = hoa_with_counts().get(pk=hoa.pk)
        self.assertFalse(hoa.has_major_shareholder)

        hoa = baker.make(HomeownerAssociation, number_of_apartments=12)
        baker.make(
            Owner,
            homeowner_association=hoa,
            number_of_apartments=8,
            type="Natuurlijk persoon",
        )

        hoa = hoa_with_counts().get(pk=hoa.pk)
        self.assertFalse(hoa.has_major_shareholder)

    def test_is_priority_neighborhood_true(self):
        neighborhood = baker.make(Neighborhood, priority_neighborhood=True)
        hoa = baker.make(HomeownerAssociation, neighborhood=neighborhood)

        hoa = hoa_with_counts().get(pk=hoa.pk)

        self.assertTrue(hoa.is_priority_neighborhood)

    def test_is_priority_neighborhood_false(self):
        zip_code = "5678CD"
        hoa = baker.make(HomeownerAssociation, zip_code=zip_code)

        hoa = hoa_with_counts().get(pk=hoa.pk)

        self.assertFalse(hoa.is_priority_neighborhood)

    def test_is_priority_neighborhood_no_zip_code(self):
        hoa = baker.make(HomeownerAssociation, zip_code=None)

        hoa = hoa_with_counts().get(pk=hoa.pk)

        self.assertFalse(hoa.is_priority_neighborhood)

    def test_is_priority_neighborhood_empty_zip_code(self):
        hoa = baker.make(HomeownerAssociation, zip_code="")

        hoa = hoa_with_counts().get(pk=hoa.pk)

        self.assertFalse(hoa.is_priority_neighborhood)

    def test_course_participant_count_with_course_participants(self):
        hoa = baker.make(HomeownerAssociation)

        baker.make(Contact, homeowner_association=hoa, course_date=date(2024, 1, 15))
        baker.make(Contact, homeowner_association=hoa, course_date=date(2024, 2, 20))
        baker.make(Contact, homeowner_association=hoa, course_date=date(2024, 3, 10))
        baker.make(Contact, homeowner_association=hoa, course_date=None)

        hoa = hoa_with_counts().get(pk=hoa.pk)

        self.assertEqual(hoa.course_participant_count, 3)

    def test_course_participant_count_no_participants(self):
        hoa = baker.make(HomeownerAssociation)

        baker.make(Contact, homeowner_association=hoa, course_date=None)
        baker.make(Contact, homeowner_association=hoa, course_date=None)

        hoa = hoa_with_counts().get(pk=hoa.pk)

        self.assertEqual(hoa.course_participant_count, 0)

    def test_course_participant_count_no_contacts(self):
        hoa = baker.make(HomeownerAssociation)

        hoa = hoa_with_counts().get(pk=hoa.pk)

        self.assertEqual(hoa.course_participant_count, 0)
