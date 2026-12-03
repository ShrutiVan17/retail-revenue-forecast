import pytest

from revforecast import data


@pytest.fixture(scope="session")
def tx():
    return data.make_demo_transactions(n_customers=600, n_products=120)
