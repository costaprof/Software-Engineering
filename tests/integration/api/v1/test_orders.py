import pytest

import app.api.v1.endpoints.order.crud as order_crud
from app.api.v1.endpoints.order.schemas import OrderCreateSchema
import app.api.v1.endpoints.user.crud as user_crud
from app.api.v1.endpoints.user.schemas import UserCreateSchema
from app.database.connection import SessionLocal
from decimal import Decimal


@pytest.fixture(scope='module')
def db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def test_order_create_read_delete(db):
    test_address = {
        'street': 'Test Street',
        'post_code': Decimal(64283),
        'house_number': Decimal(33),
        'country': 'Test Country',
        'town': 'Test Town',
        'first_name': 'Dick',
        'last_name': 'Johnson',
    }
    new_user_name = 'Dick'

    # Arrange: Instantiate a new user object
    user = UserCreateSchema(username=new_user_name)

    # Act: Add user to database
    db_user = user_crud.create_user(user, db)
    test_user_id = db_user.id

    number_of_orders_before = len(order_crud.get_all_orders(db))

    # Arrange: Instantiate a new order object
    order = OrderCreateSchema(address=test_address,
                              user_id=test_user_id)

    # Act: Add order to database
    db_order = order_crud.create_order(order, db)
    created_order_id = db_order.id

    # Assert: One more order in database
    orders = order_crud.get_all_orders(db)
    assert len(orders) == number_of_orders_before + 1

    # Act: Re-read order from database
    read_order = order_crud.get_order_by_id(created_order_id, db)

    # Assert: Correct order was stored in database
    assert read_order.id == created_order_id
    assert read_order.user_id == test_user_id

    # Act: Delete order
    order_crud.delete_order_by_id(created_order_id, db)

    # Assert: Correct number of orders in database after deletion
    orders = order_crud.get_all_orders(db)
    assert len(orders) == number_of_orders_before

    # Assert: Correct order was deleted from database
    deleted_order = order_crud.get_order_by_id(created_order_id, db)
    assert deleted_order is None

    # Delete: Temporary user
    user_crud.delete_user_by_id(test_user_id, db)
