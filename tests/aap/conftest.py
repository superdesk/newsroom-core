from quart import Config
from pytest import fixture

from superdesk.db import clean_dbs

from newsroom.web.factory import get_app
from newsroom.tests.conftest import client, root  # noqa: F401
from newsroom.tests.app import get_test_config


@fixture
async def app():
    cfg = Config(root)
    cfg.from_object("tests.aap.settings")
    app = get_app(config=get_test_config(dict(cfg)), testing=True)
    async with app.app_context():
        await clean_dbs(app, init_indexes=True)
        yield app
