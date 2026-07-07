from fastapi import FastAPI, HTTPException, status
from sqlalchemy import create_engine, Column, Integer, String
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = "mysql+pymysql://root:password@localhost:3306/ecommerce_db"

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class OrderModel(Base):
    __tablename__ = "orders"
    id = Column(Integer, primary_key=True)
    customer_name = Column(String(100))
    total_price = Column(Integer)

app = FastAPI()

@app.get("/orders/{order_id}")
def get_order_detail(order_id: int):
    db = SessionLocal()
    try:
        # Sử dụng .first() thay vì .one() để tránh crash hệ thống khi id không tồn tại
        order = db.query(OrderModel).filter(OrderModel.id == order_id).first()
        
        # Kiểm tra nếu không tìm thấy đơn hàng (order là None)
        if not order:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Order not found"
            )
            
        return {"id": order.id, "customer": order.customer_name}
        
    finally:
        # Bắt buộc đóng kết nối để giải phóng tài nguyên cho Database
        db.close()