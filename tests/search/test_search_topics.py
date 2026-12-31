from quart import json
from unittest.mock import patch

from bson import ObjectId

from newsroom.search.filters import prefill_products
from newsroom.search.types import BaseSearchRequestArgs, NewshubSearchRequest
from newsroom.types import CompanyResource, ProductResourceModel, SectionEnum, UserResourceModel

# from newsroom.agenda.agenda import AgendaService
from newsroom.wire.search import WireSearchService


async def test_prefill_products_company_cache(app, mocker):
    company = CompanyResource(id=ObjectId(), name="Company")
    other_company = CompanyResource(id=ObjectId(), name="Other")
    company_product = ProductResourceModel(id=ObjectId(), name="Company product")
    user_products = [ProductResourceModel(id=ObjectId(), name=f"User product {i}") for i in range(2)]
    users = [
        UserResourceModel(
            id=ObjectId(),
            email=f"user{i}@example.com",
            first_name="Test",
            last_name="User",
            company=company.id,
            products=[{"_id": product.id, "section": "wire"}],
        )
        for i, product in enumerate(user_products)
    ]

    async def company_lookup(company, navigation_ids, product_type, unlimited_only):
        return [] if company.id == other_company.id else [company_product]

    company_lookup_mock = mocker.patch(
        "newsroom.search.filters.get_products_by_company_async", side_effect=company_lookup
    )
    mocker.patch(
        "newsroom.search.filters.get_products_by_user_async",
        side_effect=lambda user, section, navigation_ids: [user_products[users.index(user)]],
    )
    cache = {}
    first = NewshubSearchRequest(section=SectionEnum.WIRE, company=company, user=users[0])
    second = NewshubSearchRequest(section=SectionEnum.WIRE, company=company, user=users[1])
    await prefill_products(first, cache)
    first.products.clear()
    await prefill_products(second, cache)
    assert second.products == [user_products[1], company_product]
    assert company_lookup_mock.await_count == 1

    navigation_id = ObjectId()
    requests = [
        NewshubSearchRequest(
            section=SectionEnum.WIRE,
            company=company,
            args=BaseSearchRequestArgs(navigation_ids=[navigation_id]),
        ),
        NewshubSearchRequest(section=SectionEnum.AGENDA, company=company),
        NewshubSearchRequest(section=SectionEnum.WIRE, company=other_company),
    ]
    for request in requests:
        await prefill_products(request, cache)
    await prefill_products(requests[-1], cache)
    assert requests[-1].products == []
    assert company_lookup_mock.await_count == 4

    await prefill_products(second, {})
    assert company_lookup_mock.await_count == 5


def assert_no_aggs(service, search):
    with patch.object(service, "internal_get") as mock_get:
        service.get_items_by_query(search)
        mock_get.assert_called_once()
        req = mock_get.call_args[0][0]
        source = json.loads(req.args.get("source"))
        assert "aggs" not in source


async def test_get_topic_query_wire(app):
    service = WireSearchService()
    search = service.get_topic_query(
        {"query": "topic-query"},
        {"user_type": "administrator"},
        None,
        {},
        args={"es_highlight": 1, "ids": ["item-id"]},
    )

    assert search is not None
    assert "bool" in search.query
    assert {"ids": {"values": ["item-id"]}} in search.query["bool"]["must"]
    assert "aggs" not in search.query

    assert_no_aggs(service, search)


# async def test_get_topic_query_agenda(app):
#     service = AgendaService()
#     search = service.get_topic_query(
#         {"query": "topic-query"},
#         {"user_type": "administrator"},
#         None,
#         {},
#         args={"es_highlight": 1, "ids": ["item-id"]},
#     )
#
#     assert search is not None
#     assert "bool" in search.query
#     assert {"ids": {"values": ["item-id"]}} in search.query["bool"]["filter"]
#     assert "aggs" not in search.query
#
#     assert_no_aggs(service, search)
