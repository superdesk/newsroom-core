from unittest.mock import patch

import pytest
from flask_caching.backends import SimpleCache
from quart import Quart, Config

from newsroom.factory.cache import NewshubCache


@pytest.mark.parametrize(
    ("legacy", "modern"),
    [
        ("null", "NullCache"),
        ("simple", "SimpleCache"),
        ("filesystem", "FileSystemCache"),
        ("redis", "RedisCache"),
    ],
)
def test_cache_legacy_types(legacy: str, modern: str) -> None:
    app = Quart(__name__)
    app.config["CACHE_TYPE"] = legacy
    with patch("flask_caching.Cache.init_app"):
        NewshubCache(app)
    assert app.config["CACHE_TYPE"] == modern


@pytest.mark.parametrize("cache_type", ["redis", "RedisCache"])
def test_cache_redis_options(cache_type: str) -> None:
    app = Quart(__name__)
    app.config["CACHE_TYPE"] = cache_type
    config = {"CACHE_OPTIONS": {"socket_timeout": 42, "health_check_interval": 30}}
    with patch("flask_caching.Cache.init_app") as init_app:
        NewshubCache(app, config=config)
    effective_config = init_app.call_args.args[1]
    assert app.config["CACHE_TYPE"] == "RedisCache"
    assert effective_config["CACHE_OPTIONS"] == {
        "socket_timeout": 42,
        "socket_connect_timeout": 2,
        "retry_on_timeout": True,
        "health_check_interval": 30,
    }


def test_cache_custom_type_is_unchanged() -> None:
    app = Quart(__name__)
    app.config["CACHE_TYPE"] = "custom.backend"
    with patch("flask_caching.Cache.init_app") as init_app:
        NewshubCache(app)
    config = init_app.call_args.args[1]
    assert config is None or config.get("CACHE_TYPE", app.config["CACHE_TYPE"]) == "custom.backend"


@pytest.mark.parametrize("cache_type", ["simple", "SimpleCache"])
def test_cache_simple_types_initialize(cache_type: str) -> None:
    app = Quart(__name__)
    app.config["CACHE_TYPE"] = cache_type
    cache = NewshubCache(app)
    backend = app.extensions["cache"][cache]
    assert isinstance(backend, SimpleCache)
    assert backend.set("key", "value")
    assert backend.get("key") == "value"


def test_cache_redis_args() -> None:
    app = Quart(__name__)
    app.config = Config(".")
    app.config.from_object("newsroom.web.default_settings")

    with patch("flask_caching.backends.RedisCache.factory") as mock_redis_backend:
        NewshubCache(app)
        args, kwargs = mock_redis_backend.call_args
        assert (
            args[3].items()
            >= {
                "default_timeout": 3600,
                "retry_on_timeout": True,
                "socket_connect_timeout": 2.0,
                "socket_timeout": 10.0,
            }.items()
        )

    app.config.update({"CACHE_REDIS_TIMEOUT": 60, "CACHE_REDIS_CONNECT_TIMEOUT": 5})
    with patch("flask_caching.backends.RedisCache.factory") as mock_redis_backend:
        NewshubCache(app)
        args, kwargs = mock_redis_backend.call_args
        assert (
            args[3].items()
            >= {
                "default_timeout": 3600,
                "retry_on_timeout": True,
                "socket_connect_timeout": 5,
                "socket_timeout": 60,
            }.items()
        )


async def test_cache_get_set(app) -> None:
    # Use ``test_app`` here to make sure background task is finished before proceeding
    async with app.test_app():
        app.cache.set_in_background("foo", "bar")

    foo = await app.cache.get_in_background("foo")
    assert foo == "bar"


async def test_cache_many(app) -> None:
    number_of_docs = 100
    docs = {}
    for i in range(number_of_docs):
        docs[f"key{i}"] = f"value{i}"
    async with app.test_app():
        app.cache.set_many_in_background(docs)

    results = await app.cache.get_dict_in_background(docs.keys())
    for i in range(number_of_docs):
        assert results[f"key{i}"] == f"value{i}"
