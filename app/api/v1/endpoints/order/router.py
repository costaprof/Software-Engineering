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
    logging.info("Fetching all orders.")
    orders = order_crud.get_all_orders(db)
    logging.info(f"Retrieved {len(orders)} orders.")
    return orders


@router.post('', response_model=OrderSchema, status_code=status.HTTP_201_CREATED, tags=['order'])
def create_order(order: OrderCreateSchema, db: Session = Depends(get_db),
                 copy_order_id: Optional[uuid.UUID] = None):
    logging.info(f"Creating a new order for user ID: {order.user_id}")
    if user_crud.get_user_by_id(order.user_id, db) is None:
        logging.warning(f"User ID: {order.user_id} not found.")
        raise HTTPException(status_code=404)

    # Create Order
    new_order = order_crud.create_order(order, db)
    logging.info(f"Order ID: {new_order.id} created.")

    # Check if Copy Order is specified
    if copy_order_id is None:
        return new_order

    # Check Copy Order
    logging.info(f"Copying order ID: {copy_order_id} into new order ID: {new_order.id}")
    copy_order = order_crud.get_order_by_id(copy_order_id, db)
    if not copy_order:
        order_crud.delete_order_by_id(new_order.id, db)
        raise HTTPException(status_code=404)

    # Copy Pizzas
    for pizza in copy_order.pizzas:
        pizza_type = pizza.pizza_type
        if not stock_ingredients_crud.ingredients_are_available(pizza_type):
            logging.warning(f"Not enough stock for pizza type ID: {pizza_type.id}. Deleting order ID: {new_order.id}")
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
            logging.warning(f"Not enough stock for beverage ID: {beverage_quantity.beverage_id}. Deleting order ID: {new_order.id}")
            order_crud.delete_order_by_id(new_order.id, db)
            raise HTTPException(status_code=409, detail='Conflict')

        order_crud.create_beverage_quantity(new_order, schema, db)

    return new_order


@router.get('/{order_id}', response_model=OrderSchema, tags=['order'])
def get_order(order_id: uuid.UUID, db: Session = Depends(get_db)):
    logging.info(f"Fetching order by ID: {order_id}")
    order = order_crud.get_order_by_id(order_id, db)
    if not order:
        logging.warning(f"Order ID: {order_id} not found.")
        return Response(status_code=status.HTTP_404_NOT_FOUND)

    logging.info(f"Order ID: {order_id} retrieved successfully.")
    return order


@router.delete('/{order_id}', response_model=None, tags=['order'])
def delete_order(order_id: uuid.UUID, db: Session = Depends(get_db)):
    logging.info(f"Deleting order by ID: {order_id}")
    order = order_crud.get_order_by_id(order_id, db)
    if not order:
        logging.warning(f"Order ID: {order_id} not found.")
        return Response(status_code=status.HTTP_404_NOT_FOUND)

    ordered_pizzas = order.pizzas
    if ordered_pizzas:
        logging.info(f"Increasing stock for pizzas in order ID: {order_id}")
        for pizza in ordered_pizzas:
            stock_ingredients_crud.increase_stock_of_ingredients(pizza.pizza_type, db)

    order_beverages = order_crud.get_joined_beverage_quantities_by_order(order_id, db)
    if order_beverages:
        logging.info(f"Increasing stock for beverages in order ID: {order_id}")
        for order_beverage in order_beverages:
            stock_beverage_crud.change_stock_of_beverage(order_beverage.beverage.id, order_beverage.quantity, db)

    order_crud.delete_order_by_id(order_id, db)
    logging.info(f"Order ID: {order_id} deleted successfully.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post('/{order_id}/pizzas', response_model=PizzaWithoutPizzaTypeSchema, tags=['order'])
def add_pizza_to_order(
        order_id: uuid.UUID,
        schema: PizzaCreateSchema,
        db: Session = Depends(get_db),
):
    order = order_crud.get_order_by_id(order_id, db)
    if not order:
        logging.warning(f"Order ID: {order_id} not found.")
        return Response(status_code=status.HTTP_404_NOT_FOUND)

    price = order_crud.get_price_of_order(order_id, db)
    logging.info(f"Order ID: {order_id} updated, new price: {price}")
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
    order = order_crud.get_order_by_id(order_id, db)
    if not order:
        logging.warning(f"Order {order_id} not found when trying to get its user.")
        return Response(status_code=status.HTTP_404_NOT_FOUND)

    order = order_crud.get_order_by_id(order_id, db)
    if not order:
        logging.warning(f"Order {order_id} not found when trying to get its user.")
        raise HTTPException(status_code=404)
    user = order.user
    return user
