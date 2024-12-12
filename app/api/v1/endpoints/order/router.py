import uuid
import logging
from typing import List, Optional, TypeVar

from fastapi import APIRouter, Depends, Request, Response, status, HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

import app.api.v1.endpoints.beverage.crud as beverage_crud
import app.api.v1.endpoints.order.crud as order_crud
import app.api.v1.endpoints.order.stock_logic.stock_beverage_crud as stock_beverage_crud
import app.api.v1.endpoints.order.stock_logic.stock_ingredients_crud as stock_ingredients_crud
import app.api.v1.endpoints.pizza_type.crud as pizza_type_crud
import app.api.v1.endpoints.user.crud as user_crud
from app.api.v1.endpoints.order.schemas \
    import OrderSchema, PizzaCreateSchema, JoinedPizzaPizzaTypeSchema, \
    PizzaWithoutPizzaTypeSchema, OrderBeverageQuantityCreateSchema, JoinedOrderBeverageQuantitySchema, \
    OrderPriceSchema, OrderBeverageQuantityBaseSchema, OrderCreateSchema
from app.api.v1.endpoints.user.schemas import UserSchema
from app.database.connection import SessionLocal

router = APIRouter()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get('', response_model=List[OrderSchema], tags=['order'])
def get_all_orders(db: Session = Depends(get_db)):
    logging.info('Fetching all orders.')
    orders = order_crud.get_all_orders(db)
    logging.info(f'Retrieved {len(orders)} orders.')
    return orders


@router.post('', response_model=OrderSchema, status_code=status.HTTP_201_CREATED, tags=['order'])
def create_order(order: OrderCreateSchema, db: Session = Depends(get_db),
                 copy_order_id: Optional[uuid.UUID] = None):
    logging.info(f'Creating a new order for user ID: {order.user_id}')
    if user_crud.get_user_by_id(order.user_id, db) is None:
        logging.warning(f'User ID: {order.user_id} not found.')
        raise HTTPException(status_code=404)

    # Create Order
    new_order = order_crud.create_order(order, db)
    logging.info(f'Order ID: {new_order.id} created.')

    # Check if Copy Order is specified
    if copy_order_id is None:
        return new_order

    # Check Copy Order
    logging.info(f'Copying order ID: {copy_order_id} into new order ID: {new_order.id}')
    copy_order = order_crud.get_order_by_id(copy_order_id, db)
    if not copy_order:
        order_crud.delete_order_by_id(new_order.id, db)
        logging.warning(f'Copy order {copy_order} with ID {copy_order_id} not found')
        raise HTTPException(status_code=404)

    # Copy Pizzas
    for pizza in copy_order.pizzas:
        pizza_type = pizza.pizza_type
        if not stock_ingredients_crud.ingredients_are_available(pizza_type):
            logging.warning(f'Not enough stock for pizza type ID: {pizza_type.id}. '
                            f'Deleting order ID: {new_order.id}')
            order_crud.delete_order_by_id(new_order.id, db)
            raise HTTPException(status_code=409, detail='Conflict')

        order_crud.add_pizza_to_order(new_order, pizza_type, db)
        stock_ingredients_crud.reduce_stock_of_ingredients(pizza_type, db)

    # Copy Beverages
    for beverage_quantity in copy_order.beverages:
        schema = OrderBeverageQuantityCreateSchema(
            **{'quantity': beverage_quantity.quantity, 'beverage_id': beverage_quantity.beverage_id})
        if not stock_beverage_crud.change_stock_of_beverage(beverage_quantity.beverage_id,
                                                            -beverage_quantity.quantity, db):
            logging.warning(f'Not enough stock for beverage ID: {beverage_quantity.beverage_id}. '
                            f'Deleting order ID: {new_order.id}')
            order_crud.delete_order_by_id(new_order.id, db)
            raise HTTPException(status_code=409, detail='Conflict')

        order_crud.create_beverage_quantity(new_order, schema, db)

    return new_order


@router.get('/{order_id}', response_model=OrderSchema, tags=['order'])
def get_order(order_id: uuid.UUID, db: Session = Depends(get_db)):
    logging.info(f'Fetching order by ID: {order_id}')
    order = order_crud.get_order_by_id(order_id, db)
    if not order:
        logging.warning(f'Order ID: {order_id} not found.')
        return Response(status_code=status.HTTP_404_NOT_FOUND)

    logging.info(f'Order ID: {order_id} retrieved successfully.')
    return order


@router.delete('/{order_id}', response_model=None, tags=['order'])
def delete_order(order_id: uuid.UUID, db: Session = Depends(get_db)):
    logging.info(f'Deleting order by ID: {order_id}')
    order = order_crud.get_order_by_id(order_id, db)
    if not order:
        logging.warning(f'Order ID: {order_id} not found.')
        return Response(status_code=status.HTTP_404_NOT_FOUND)

    ordered_pizzas = order.pizzas
    if ordered_pizzas:
        logging.info(f'Increasing stock for pizzas in order ID: {order_id}')
        for pizza in ordered_pizzas:
            stock_ingredients_crud.increase_stock_of_ingredients(pizza.pizza_type, db)
    order_beverages = order_crud.get_joined_beverage_quantities_by_order(order_id, db)
    if order_beverages:
        logging.info(f'Increasing stock for beverages in order ID: {order_id}')
        for order_beverage in order_beverages:
            stock_beverage_crud.change_stock_of_beverage(order_beverage.beverage.id, order_beverage.quantity, db)
    order_crud.delete_order_by_id(order_id, db)
    logging.info(f'Order ID: {order_id} deleted successfully.')
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post('/{order_id}/pizzas', response_model=PizzaWithoutPizzaTypeSchema, tags=['order'])
def add_pizza_to_order(
        order_id: uuid.UUID,
        schema: PizzaCreateSchema,
        db: Session = Depends(get_db),
):
    logging.info(f'Adding pizza to order {order_id}.')
    order = order_crud.get_order_by_id(order_id, db)
    if not order:
        logging.warning(f'Order {order_id} not found.')
        return Response(status_code=status.HTTP_404_NOT_FOUND)
    pizza_type = pizza_type_crud.get_pizza_type_by_id(schema.pizza_type_id, db)
    if not pizza_type:
        logging.warning(f'Pizza type {schema.pizza_type_id} not found.')
        return Response(status_code=status.HTTP_404_NOT_FOUND)
    if not stock_ingredients_crud.ingredients_are_available(pizza_type):
        logging.warning(f'Ingredients not available for pizza type {schema.pizza_type_id}.')
        return Response(status_code=status.HTTP_409_CONFLICT)
    stock_ingredients_crud.reduce_stock_of_ingredients(pizza_type, db)
    logging.info(f'Stock reduced for pizza type {schema.pizza_type_id}.')
    pizza = order_crud.add_pizza_to_order(order, pizza_type, db)
    logging.info(f'Pizza added to order {order_id}. Pizza ID: {pizza.id}.')
    return pizza


@router.get('/{order_id}/pizzas', response_model=List[JoinedPizzaPizzaTypeSchema], tags=['order'])
def get_pizzas_from_order(
        order_id: uuid.UUID,
        db: Session = Depends(get_db),
):
    logging.info(f'Fetching pizzas for order {order_id}.')
    order = order_crud.get_order_by_id(order_id, db)
    if not order:
        logging.warning(f'Order {order_id} not found.')
        return Response(status_code=status.HTTP_404_NOT_FOUND)

    pizzas = order_crud.get_all_pizzas_of_order(order, db)
    logging.info(f'Found {len(pizzas)} pizzas for order {order_id}.')
    return pizzas


@router.delete('/{order_id}/pizzas', response_model=None, tags=['order'])
def delete_pizza_from_order(
        order_id: uuid.UUID,
        pizza: PizzaWithoutPizzaTypeSchema,
        db: Session = Depends(get_db),
):
    logging.info(f'Deleting pizza {pizza.id} from order {order_id}.')
    order = order_crud.get_order_by_id(order_id, db)
    if not order:
        logging.warning(f'Order {order_id} not found.')
        return Response(status_code=status.HTTP_404_NOT_FOUND)

    pizza_entity = order_crud.get_pizza_by_id(pizza.id, db)
    if not pizza_entity:
        logging.warning(f'Pizza {pizza.id} not found in order {order_id}.')
        return Response(status_code=status.HTTP_404_NOT_FOUND)

    stock_ingredients_crud.increase_stock_of_ingredients(pizza_entity.pizza_type, db)
    logging.info(f'Stock increased for pizza type {pizza_entity.pizza_type.id}.')

    if not order_crud.delete_pizza_from_order(order, pizza.id, db):
        logging.error(f'Failed to delete pizza {pizza.id} from order {order_id}.')
        return Response(status_code=status.HTTP_404_NOT_FOUND)

    logging.info(f'Pizza {pizza.id} deleted from order {order_id}.')
    return Response(status_code=status.HTTP_200_OK)


# Due to mypy error, this workaround is needed for Union
# see pull request https://github.com/python/mypy/pull/8779
# should be fixed in near future
MyPyEitherItem = TypeVar(
    'MyPyEitherItem',
    List[OrderBeverageQuantityCreateSchema],
    List[JoinedOrderBeverageQuantitySchema],
    None,
)


@router.get(
    '/{order_id}/beverages',
    response_model=MyPyEitherItem,
    tags=['order'],
)
def get_order_beverages(
        order_id: uuid.UUID,
        db: Session = Depends(get_db),
        join: bool = False,
):
    logging.info(f'Fetching beverages for order {order_id}. Join flag: {join}')
    order = order_crud.get_order_by_id(order_id, db)
    if not order:
        logging.warning(f'Order {order_id} not found.')
        return Response(status_code=status.HTTP_404_NOT_FOUND)

    order = order_crud.get_order_by_id(order_id, db)
    beverages = order.beverages
    if join:
        logging.info(f'Fetching joined beverage quantities for order {order_id}.')
        beverages = order_crud.get_joined_beverage_quantities_by_order(order.id, db)

    logging.info(f'Retrieved {len(beverages)} beverages for order {order_id}.')
    return beverages


@router.post(
    '/{order_id}/beverages',
    response_model=OrderBeverageQuantityCreateSchema,
    status_code=status.HTTP_201_CREATED,
    tags=['order'],
)
def create_order_beverage(
        order_id: uuid.UUID,
        beverage_quantity: OrderBeverageQuantityCreateSchema,
        request: Request,
        db: Session = Depends(get_db),
):
    logging.info(f'Creating beverage quantity for order {order_id}.')
    order = order_crud.get_order_by_id(order_id, db)
    if not order:
        logging.warning(f'Order {order_id} not found.')
        return Response(status_code=status.HTTP_404_NOT_FOUND)

    # Check if new Quantity is valid
    if beverage_quantity.quantity <= 0:
        logging.warning(f'Invalid beverage quantity: {beverage_quantity.quantity}')
        raise HTTPException(status_code=422)

    beverage = beverage_crud.get_beverage_by_id(beverage_quantity.beverage_id, db)
    if not beverage:
        logging.warning(f'Beverage ID {beverage_quantity.beverage_id} not found.')
        raise HTTPException(status_code=404)

    beverage_quantity_found = order_crud.get_beverage_quantity_by_id(order_id, beverage_quantity.beverage_id, db)
    if beverage_quantity_found:
        logging.info('Beverage quantity already exists. Redirecting to GET endpoint.')
        url = request.url_for('get_order_beverages', order_id=beverage_quantity_found.order_id)
        return RedirectResponse(url=url, status_code=status.HTTP_303_SEE_OTHER)
    # Change Stock of Beverage if enough is available
    if not stock_beverage_crud.beverage_is_available(beverage_quantity.beverage_id, beverage_quantity.quantity, db):
        logging.warning(f'Insufficient stock for beverage {beverage_quantity.beverage_id}.')
        raise HTTPException(status_code=409, detail='Conflict')
    stock_beverage_crud.change_stock_of_beverage(beverage_quantity.beverage_id, -beverage_quantity.quantity, db)
    logging.info(f'Stock updated for beverage {beverage_quantity.beverage_id}.')
    new_beverage_quantity = order_crud.create_beverage_quantity(order, beverage_quantity, db)
    logging.info(f'Created new beverage quantity for order {order_id}. ID: {new_beverage_quantity.id}')
    return new_beverage_quantity


@router.put(
    '/{order_id}/beverages',
    response_model=OrderBeverageQuantityBaseSchema,
    tags=['order'],
)
def update_beverage_of_order(
        order_id: uuid.UUID,
        beverage_quantity: OrderBeverageQuantityCreateSchema,
        db: Session = Depends(get_db),
):
    logging.info(f'Updating beverage {beverage_quantity.beverage_id} for order {order_id}.')
    order = order_crud.get_order_by_id(order_id, db)
    if not order:
        logging.warning(f'Order {order_id} not found.')
        return Response(status_code=status.HTTP_404_NOT_FOUND)

    # Check if new Quantity is valid
    if beverage_quantity.quantity <= 0:
        logging.warning(f'Invalid beverage quantity: {beverage_quantity.quantity}')
        return Response(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY)

    beverage_id = beverage_quantity.beverage_id
    order_beverage_quantity = order_crud.get_beverage_quantity_by_id(order_id, beverage_id, db)
    if not order_beverage_quantity:
        logging.warning(f'Beverage quantity not found for ID {beverage_id} in order {order_id}.')
        raise HTTPException(status_code=404)
    new_quantity = beverage_quantity.quantity
    old_quantity = order_beverage_quantity.quantity
    if not stock_beverage_crud.change_stock_of_beverage(beverage_id, old_quantity - new_quantity, db):
        raise HTTPException(status_code=409, detail='Conflict')
        # Update
    new_order_beverage_quantity = order_crud.update_beverage_quantity_of_order(
        order_id, beverage_quantity.beverage_id, beverage_quantity.quantity, db)
    # Return updated OrderBeverageQuantity
    if new_order_beverage_quantity:
        return new_order_beverage_quantity
    else:
        logging.warning(f'Insufficient stock for updating beverage {beverage_id}, throwing 404.')
        raise HTTPException(status_code=404)


@router.delete(
    '/{order_id}/beverages', response_model=None, tags=['order'],
)
def delete_beverage_from_order(
        order_id: uuid.UUID,
        beverage_id: uuid.UUID,
        db: Session = Depends(get_db),
):
    logging.info(f'Deleting beverage {beverage_id} from order {order_id}.')
    order = order_crud.get_order_by_id(order_id, db)
    if not order:
        logging.warning(f'Order {order_id} not found.')
        return Response(status_code=status.HTTP_404_NOT_FOUND)

    order_beverage = order_crud.get_beverage_quantity_by_id(order_id, beverage_id, db)
    if not order_beverage:
        logging.warning(f'Beverage {beverage_id} not found in order {order_id}.')
        raise HTTPException(status_code=404)
    # Increase Stock by the quantity of the deleted order
    order_quantity = order_beverage.quantity
    stock_beverage_crud.change_stock_of_beverage(beverage_id, order_quantity, db)
    # Delete OrderBeverageQuantity
    logging.info(f'Stock replenished for beverage {beverage_id}.')

    order_crud.delete_beverage_from_order(order_id, beverage_id, db)
    logging.info(f'Beverage {beverage_id} deleted from order {order_id}.')
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    '/{order_id}/price',
    status_code=status.HTTP_200_OK,
    response_model=OrderPriceSchema,
    tags=['order'],
)
def get_price_of_order(
        order_id: uuid.UUID,
        db: Session = Depends(get_db),
):
    logging.info(f'Fetching price for order {order_id}.')
    order = order_crud.get_order_by_id(order_id, db)
    if not order:
        logging.warning(f'Order {order_id} not found.')
        return Response(status_code=status.HTTP_404_NOT_FOUND)

    price = order_crud.get_price_of_order(order_id, db)
    logging.info(f'Price for order {order_id}: {price}')
    return OrderPriceSchema(**{
        'price': price,
    })


@router.get('/{order_id}/user',
            status_code=status.HTTP_200_OK,
            response_model=UserSchema,
            tags=['order'],
            )
def get_user_of_order(
        order_id: uuid.UUID,
        db: Session = Depends(get_db),
):
    logging.info(f'Fetching user for order {order_id}.')
    order = order_crud.get_order_by_id(order_id, db)
    if not order:
        logging.warning(f'Order {order_id} not found.')
        return Response(status_code=status.HTTP_404_NOT_FOUND)

    order = order_crud.get_order_by_id(order_id, db)
    if not order:
        logging.info(f'Order {order_id} not found.')
        raise HTTPException(status_code=404)
    user = order.user
    logging.info(f'User for order {order_id}: {user.id}')
    return user
