import uuid
import logging

from sqlalchemy.orm import Session

import app.api.v1.endpoints.beverage.crud as beverage_crud
from app.database.models import Beverage


def beverage_is_available(beverage_id: uuid.UUID, amount: int, db: Session):
    # Get Beverage
    logging.info(f'Checking availability for beverage ID: '
                 f'{beverage_id}, Amount: {amount}')
    beverage = beverage_crud.get_beverage_by_id(beverage_id, db)
    # Check if Beverage exists
    if beverage:
        # If there is enough stock return true. Stock CAN be zero
        logging.info(f'Beverage ID: {beverage_id} is available. '
                     f'Stock: {beverage.stock}')
        return beverage.stock >= amount
    else:
        logging.warning(f'Beverage ID: {beverage_id} not found.')
        return False


def change_stock_of_beverage(beverage_id: uuid.UUID, change_amount: int, db: Session):
    logging.info(f'Changing stock for beverage ID: {beverage_id}, '
                 f'Change amount: {change_amount}')
    # Get Beverage
    beverage = db.query(Beverage).filter(Beverage.id == beverage_id).first()

    # Check if Beverage exists and if Stock is not getting smaller than zero
    logging.info('checking if beverage exists and ')
    if beverage and beverage.stock + change_amount >= 0:
        setattr(beverage, 'stock', beverage.stock + change_amount)
        db.commit()
        db.refresh(beverage)
        logging.info(f'Beverage ID: {beverage_id} stock updated successfully. '
                     f'New stock: {beverage.stock}. Change: {change_amount}')
        return True

    logging.warning(f'Beverage ID: {beverage_id} stock update failed. Insufficient stock. '
                    f'Current stock: {beverage.stock}, Change: {change_amount}')
    return False
