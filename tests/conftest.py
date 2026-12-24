import pytest

from wholesale import forecast, pipeline, warehouse


@pytest.fixture(scope="session")
def result():
    return pipeline.run()


@pytest.fixture(scope="session")
def con(result, tmp_path_factory):
    # A temporary database, so running the tests never touches the project's own
    path, warehouse.cfg.DB_PATH = warehouse.cfg.DB_PATH, tmp_path_factory.mktemp("db") / "test.db"
    yield warehouse.build(result)
    warehouse.cfg.DB_PATH = path


@pytest.fixture(scope="session")
def marts(con):
    return warehouse.marts(con)


@pytest.fixture(scope="session")
def fc(result):
    return forecast.run(forecast.weekly_series(result.sales))
