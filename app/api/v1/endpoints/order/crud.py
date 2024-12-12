import uuid
import logging
from typing import List
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.v1.endpoints.order.address.crud import create_address
from app.api.v1.endpoints.order.schemas import \
    JoinedPizzaPizzaTypeSchema, OrderBeverageQuantityCreateSchema, OrderCreateSchema
from app.database.models import Order, Pizza, PizzaType, OrderBeverageQuantity, Beverage, OrderStatus


def create_order(schema: OrderCreateSchema, db: Session):
    logging.info(f"Creating order for user_id: {schema.user_id}")
    address = create_address(schema.address, db)
    order = Order(user_id=schema.user_id)
    order.address = address
    db.add(order)
    db.commit()
    logging.info(f"Order created with ID: {order.id}")
    return order


def get_order_by_id(order_id: uuid.UUID, db: Session):
    logging.info(f"Fetching order by ID: {order_id}")
    entity = db.query(Order).filter(Order.id == order_id).first()
    if not entity:
        logging.warning(f"Order with ID {order_id} not found.")
    return entity


def get_all_orders(db: Session):
    logging.info("Fetching all orders.")
    entities = db.query(Order).all()
    return entities


def delete_order_by_id(order_id: uuid.UUID, db: Session):
    logging.info(f"Deleting order by ID: {order_id}")
    entity = get_order_by_id(order_id, db)
    if entity:
        db.delete(entity)
        db.commit()
        logging.info(f"Order with ID {order_id} deleted.")
    else:
        logging.warning(f"Order with ID {order_id} not found for deletion.")


def update_order_status(order: Order, changed_order: OrderStatus, db: Session):
    logging.info(f"Updating order status for order ID: {order.id} to {changed_order}.")
    setattr(order, 'order_status', changed_order)
    db.commit()
    db.refresh(order)
    logging.info(f"Order status updated for ID: {order.id}.")
    return order


def create_pizza(pizza_type: PizzaType, db: Session):
    logging.info(f"Creating pizza of type ID: {pizza_type.id}.")
    entity = Pizza()
    if pizza_type:
        entity.pizza_type_id = pizza_type.id
    db.add(entity)
    db.commit()
    logging.info(f"Pizza created with ID: {entity.id}")
    return entity


def add_pizza_to_order(order: Order, pizza_type: PizzaType, db: Session):
    logging.info(f"Adding pizza of type ID: {pizza_type.id} to order ID: {order.id}.")
    pizza = create_pizza(pizza_type, db)
    order.pizzas.append(pizza)
    db.commit()
    db.refresh(order)
    logging.info(f"Pizza with ID: {pizza.id} added to order ID: {order.id}.")
    return pizza


def get_pizza_by_id(pizza_id: uuid.UUID, db: Session):
    logging.info(f"Fetching pizza by ID: {pizza_id}")
    entity = db.query(Pizza).filter(Pizza.id == pizza_id).first()
    if not entity:
        logging.warning(f"Pizza with ID {pizza_id} not found.")
    return entity


def get_all_pizzas_of_order(order: Order, db: Session):
    logging.info(f"Fetching all pizzas for order ID: {order.id}.")
    pizza_types = db.query(Pizza.id, PizzaType.name, PizzaType.price, PizzaType.description, PizzaType.dough_id) \
        .join(Pizza.pizza_type) \
        .filter(Pizza.order_id == order.id)

    returnlist: List[JoinedPizzaPizzaTypeSchema] = []
    for pizza_type in pizza_types.all():
        returnlist.append(pizza_type)

    return returnlist


def delete_pizza_from_order(order: Order, pizza_id: uuid.UUID, db: Session):
    logging.info(f"Deleting pizza with ID: {pizza_id} from order ID: {order.id}.")
    entity = db.query(Pizza).filter(Pizza.order_id == order.id, Pizza.id == pizza_id).first()
    if entity:
        db.delete(entity)
        db.commit()
        logging.info(f"Pizza with ID {pizza_id} deleted from order ID: {order.id}.")
        return True
    else:
        logging.warning(f"Pizza with ID {pizza_id} not found in order ID: {order.id}.")
        return False


def create_beverage_quantity(order: Order, schema: OrderBeverageQuantityCreateSchema, db: Session):
    logging.info(f"Adding beverage to order ID: {order.id} with schema: {schema.dict()}.")
    entity = OrderBeverageQuantity(**schema.dict())
    order.beverages.append(entity)
    db.commit()
    db.refresh(order)
    logging.info(f"Beverage added to order ID: {order.id}.")
    return entity


def get_beverage_quantity_by_id(order_id: uuid.UUID, beverage_id: uuid.UUID, db: Session):
    logging.info(f"Fetching beverage quantity for order ID: {order_id}, beverage ID: {beverage_id}.")
    entity = db.query(OrderBeverageQuantity) \
        .filter(OrderBeverageQuantity.beverage_id == beverage_id,
                OrderBeverageQuantity.order_id == order_id) \
        .first()
    if not entity:
        logging.warning(f"Beverage quantity not found for order ID: {order_id}, beverage ID: {beverage_id}.")
    return entity


def get_joined_beverage_quantities_by_order(order_id: uuid.UUID, db: Session):
    logging.info(f"Fetching all beverage quantities for order ID: {order_id}.")
    entities = db.query(OrderBeverageQuantity) \
        .filter(OrderBeverageQuantity.order_id == order_id)
    return entities.all()


def update_beverage_quantity_of_order(order_id: uuid.UUID, beverage_id: uuid.UUID, new_quantity: int, db: Session):
    logging.info(f"Updating beverage quantity for order ID: {order_id}, beverage ID: {beverage_id} to {new_quantity}.")
    order_beverage = db.query(OrderBeverageQuantity).filter(order_id == OrderBeverageQuantity.order_id,
                                                            beverage_id == OrderBeverageQuantity.beverage_id).first()
    if order_beverage:
        setattr(order_beverage, 'quantity', new_quantity)
        db.commit()
        db.refresh(order_beverage)
        logging.info(f"Beverage quantity updated for order ID: {order_id}, beverage ID: {beverage_id}.")
    else:
        logging.warning(f"Beverage quantity not found for update in order ID: {order_id}, beverage ID: {beverage_id}.")
    return order_beverage


def delete_beverage_from_order(order_id: uuid.UUID, beverage_id: uuid.UUID, db: Session):
    logging.info(f"Deleting beverage with ID: {beverage_id} from order ID: {order_id}.")
    entity = db.query(OrderBeverageQuantity).filter(order_id == OrderBeverageQuantity.order_id,
                                                    beverage_id == OrderBeverageQuantity.beverage_id).first()
    if entity:
        db.delete(entity)
        db.commit()
        logging.info(f"Beverage with ID {beverage_id} deleted from order ID: {order_id}.")
        return True
    else:
        logging.warning(f"Beverage with ID {beverage_id} not found in order ID: {order_id}.")
        return False


def get_price_of_order(order_id: uuid.UUID, db: Session):
    logging.info(f"Calculating price for order ID: {order_id}.")
    price_beverage: float = 0
    for row in db.query(Beverage.price, OrderBeverageQuantity.quantity) \
            .join(OrderBeverageQuantity) \
            .join(Order) \
            .filter(Order.id == order_id):
        price_beverage += (row.price * row.quantity)

    price_pizza = db.query(func.sum(PizzaType.price)) \
        .join(Pizza) \
        .join(Order) \
        .filter(Order.id == order_id).first()[0]

    # Sum up total price
    total_price = (price_pizza or 0) + price_beverage or 0
    logging.info(f"Total price for order ID: {order_id} is {total_price}.")
    return total_price
