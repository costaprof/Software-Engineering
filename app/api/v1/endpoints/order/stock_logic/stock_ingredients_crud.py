import logging
from sqlalchemy.orm import Session

from app.database.models import PizzaType


def ingredients_are_available(pizza_type: PizzaType):
    logging.info(f'Checking ingredient availability for pizza type: {pizza_type.name}')
    if pizza_type.dough.stock == 0:
        logging.warning(f'No stock available for dough: {pizza_type.dough.name}')
        return False

    for topping_quantity in pizza_type.toppings:
        if topping_quantity.topping.stock < topping_quantity.quantity:
            logging.warning(f'Not enough stock for topping: {topping_quantity.topping.name}. '
                            f'Required: {topping_quantity.quantity}, '
                            f'Available: {topping_quantity.topping.stock}')
            return False

    logging.info(f'All ingredients are available for pizza type: {pizza_type.name}')
    return True


def reduce_stock_of_ingredients(pizza_type: PizzaType, db: Session):
    logging.info(f'Reducing stock for pizza type: {pizza_type.name}')
    pizza_type.dough.stock -= 1
    logging.info(f'Dough stock reduced for: {pizza_type.dough.name}. '
                 f'Remaining stock: {pizza_type.dough.stock}')
    for topping_quantity in pizza_type.toppings:
        topping_quantity.topping.stock -= topping_quantity.quantity
        logging.info(f'Topping stock reduced for: {topping_quantity.topping.name}. '
                     f'Remaining stock: {topping_quantity.topping.stock}')

    db.commit()
    logging.info(f'Stock reduction committed for pizza type: {pizza_type.name}')


def increase_stock_of_ingredients(pizza_type: PizzaType, db: Session):
    logging.info(f'Increasing stock for pizza type: {pizza_type.name}')
    pizza_type.dough.stock += 1
    logging.info(f'Dough stock increased for: {pizza_type.dough.name}. '
                 f'Current stock: {pizza_type.dough.stock}')

    for topping_quantity in pizza_type.toppings:
        topping_quantity.topping.stock += topping_quantity.quantity
        logging.info(f'Topping stock increased for: {topping_quantity.topping.name} '
                     f'Current stock: {topping_quantity.topping.stock}')

    db.commit()
    logging.info(f'Stock increased successfully for pizza type: {pizza_type.name}')
