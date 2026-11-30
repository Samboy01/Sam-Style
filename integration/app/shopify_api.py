"""Anrop till Shopifys Admin API (GraphQL) – används av lagersynken."""

import time
import uuid

import httpx

from . import config

API_VERSION = "2026-10"


class ShopifyError(Exception):
    pass


class ShopifyClient:
    def __init__(self, shop: str = config.SHOPIFY_SHOP, client_id: str = config.SHOPIFY_CLIENT_ID,
                 client_secret: str = config.SHOPIFY_CLIENT_SECRET):
        self.base = f"https://{shop}.myshopify.com"
        self.client_id = client_id
        self.client_secret = client_secret
        self._token: str | None = None
        self._token_expires = 0.0
        self._location_id: str | None = None

    # --- Åtkomstnyckel ("dagspasset") ---

    def _access_token(self) -> str:
        """Hämtar en åtkomstnyckel med appens Client ID och Client secret (client credentials grant).
        Nyckeln gäller i 24 timmar. Vi sparar den och hämtar en ny fem minuter innan den går ut."""
        if self._token and time.monotonic() < self._token_expires - 300:
            return self._token
        r = httpx.post(f"{self.base}/admin/oauth/access_token", timeout=20, data={
            "grant_type": "client_credentials",
            "client_id": self.client_id,
            "client_secret": self.client_secret,
        })
        if r.status_code != 200:
            raise ShopifyError(f"Kunde inte hämta åtkomstnyckel: HTTP {r.status_code}")
        body = r.json()
        self._token = body["access_token"]
        self._token_expires = time.monotonic() + body.get("expires_in", 86399)
        return self._token

    def graphql(self, query: str, variables: dict | None = None) -> dict:
        r = httpx.post(
            f"{self.base}/admin/api/{API_VERSION}/graphql.json",
            json={"query": query, "variables": variables or {}},
            headers={"X-Shopify-Access-Token": self._access_token()},
            timeout=20,
        )
        r.raise_for_status()
        body = r.json()
        if body.get("errors"):
            raise ShopifyError(f"GraphQL-fel: {body['errors']}")
        return body["data"]

    # --- Lager ---

    def location_id(self) -> str:
        """Butikens lager. Webshoppen har bara ett (antagande i integrationsspecifikationen)."""
        if self._location_id is None:
            data = self.graphql("{ locations(first: 1) { edges { node { id } } } }")
            edges = data["locations"]["edges"]
            if not edges:
                raise ShopifyError("Butiken har inget lager")
            self._location_id = edges[0]["node"]["id"]
        return self._location_id

    def find_inventory(self, sku: str) -> tuple[str, int | None] | None:
        """Slår upp en artikel på SKU. Returnerar (inventoryItem-id, nuvarande saldo) eller None om SKU:n saknas."""
        data = self.graphql(
            """query($q: String!, $loc: ID!) {
              productVariants(first: 2, query: $q) {
                edges { node { sku inventoryItem { id
                  inventoryLevel(locationId: $loc) { quantities(names: ["available"]) { quantity } }
                } } }
              }
            }""",
            {"q": f'sku:"{sku}"', "loc": self.location_id()},
        )
        # Sökningen kan ge träffar som bara liknar SKU:n, så vi kontrollerar exakt matchning.
        for edge in data["productVariants"]["edges"]:
            node = edge["node"]
            if node["sku"] == sku:
                level = node["inventoryItem"]["inventoryLevel"]
                current = level["quantities"][0]["quantity"] if level else None
                return node["inventoryItem"]["id"], current
        return None

    def set_available(self, inventory_item_id: str, quantity: int, change_from: int | None, reference: str) -> None:
        """Sätter saldot "available" på butikens lager.

        change_from är saldot vi läste nyss. Har någon ändrat saldot i Shopify sedan dess avvisar
        Shopify ändringen (CHANGE_FROM_QUANTITY_STALE), och nästa körning försöker igen.
        Idempotensnyckeln gör att ett omskickat anrop inte utförs två gånger."""
        data = self.graphql(
            """mutation($input: InventorySetQuantitiesInput!, $key: String!) {
              inventorySetQuantities(input: $input) @idempotent(key: $key) {
                userErrors { code field message }
              }
            }""",
            {
                "input": {
                    "name": "available",
                    "reason": "correction",
                    "referenceDocumentUri": reference,
                    "quantities": [{
                        "inventoryItemId": inventory_item_id,
                        "locationId": self.location_id(),
                        "quantity": quantity,
                        "changeFromQuantity": change_from,
                    }],
                },
                "key": str(uuid.uuid4()),
            },
        )
        errors = data["inventorySetQuantities"]["userErrors"]
        if errors:
            raise ShopifyError(f"Shopify avvisade saldoändringen: {errors}")
