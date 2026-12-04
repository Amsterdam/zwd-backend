import logging
import requests
from urllib.parse import quote
from django.conf import settings

from utils.exceptions import InvalidDsoResponseException, NotFoundException

logger = logging.getLogger(__name__)


class DsoClient:
    def __init__(self):
        self.headers = {
            "Authorization": f"Bearer {self._get_access_token()}",
            # DSO rejects the default "python-requests/x.y" user agent with a 403,
            # so we send a custom one ;)
            "User-Agent": "CHAMPIONS LEAGUE",
        }

    def get_hoa_name_by_bag_id(self, bag_id):
        url = f"{settings.DSO_API_URL}?brkVveIsEigendomVve=ja&votIdentificatie={bag_id}"
        response = requests.get(url, headers=self.headers)
        if response.status_code != 200:
            logger.error(
                "DSO request failed: status=%s url=%s body=%r",
                response.status_code,
                url,
                response.text[:500],
            )
            raise InvalidDsoResponseException()
        try:
            response_data = response.json()
        except ValueError:
            logger.error(
                "DSO returned invalid JSON: url=%s body=%r", url, response.text[:500]
            )
            raise InvalidDsoResponseException()
        wonen_verblijfsobject_list = response_data.get("_embedded", {}).get(
            "wonen_verblijfsobject", []
        )
        if wonen_verblijfsobject_list:
            hoa = sorted(
                wonen_verblijfsobject_list,
                key=lambda x: (x.get("brkVveStatutaireNaam") or "").lower(),
            )[0]
            return hoa["brkVveStatutaireNaam"]
        raise NotFoundException(f"HomeownerAssociation with bag ID {bag_id} not found.")

    def get_hoa_by_name(self, hoa_name):
        url = f"{settings.DSO_API_URL}?brkVveStatutaireNaam={quote(hoa_name)}&_pageSize=300"
        hoa_json = self._get_paginated_response(url)
        verblijfsobjecten = hoa_json.get("_embedded", {}).get(
            "wonen_verblijfsobject", []
        )

        # Filter for residential use only
        woon_objecten = [
            obj for obj in verblijfsobjecten if obj.get("eigWoningvoorraad") == "true"
        ]
        if not woon_objecten:
            raise NotFoundException(
                f"No addresses with residential use found for {hoa_name}."
            )
        # Use dict to deduplicate by 'votIdentificatie'
        return list({obj["votIdentificatie"]: obj for obj in woon_objecten}.values())

    def search_hoa_by_name(self, hoa_name):
        url = f"{settings.DSO_API_URL}?brkVveIsEigendomVve=ja&brkVveStatutaireNaam[like]=*{quote(hoa_name)}*&_pageSize=300"
        hoa_json = self._get_paginated_response(url)
        hoa_verblijfsobject = hoa_json["_embedded"]["wonen_verblijfsobject"]
        return list(
            {hoa["brkVveStatutaireNaam"]: hoa for hoa in hoa_verblijfsobject}.values()
        )

    def _get_paginated_response(self, url):
        response = requests.get(url, headers=self.headers)
        if response.status_code != 200:
            raise InvalidDsoResponseException()
        response_json = response.json()
        while "_links" in response_json and "next" in response_json["_links"]:
            next_page = response_json["_links"]["next"]["href"]
            paged_response = requests.get(next_page, headers=self.headers)
            paged_json = paged_response.json()
            response_json["_embedded"]["wonen_verblijfsobject"].extend(
                paged_json["_embedded"]["wonen_verblijfsobject"]
            )
            response_json["_links"] = paged_json["_links"]
        return response_json

    def _get_access_token(self):
        url = settings.DSO_AUTH_URL
        payload = {
            "client_id": settings.DSO_CLIENT_ID,
            "grant_type": "client_credentials",
            "client_secret": settings.DSO_CLIENT_SECRET,
            "scope": "openid email",
        }
        response = requests.post(url, data=payload).json()
        return response["access_token"]
