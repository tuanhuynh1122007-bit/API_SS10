from datetime import datetime
from typing import Any, Optional
from fastapi import FastAPI, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, Column, Integer, String, Boolean
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from sqlalchemy.exc import IntegrityError

# =========================================================================
# 1. CẤU HÌNH DATABASE (Thay đổi tài khoản/mật khẩu/tên DB của bạn tại đây)
# =========================================================================
DATABASE_URL = "mysql+pymysql://root:password@localhost:3306/parking_db"

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


# =========================================================================
# 2. SQLALCHEMY MODEL (Cấu trúc bảng parking_slots trong MySQL)
# =========================================================================
class ParkingSlotModel(Base):
    __tablename__ = "parking_slots"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    slot_code = Column(String(50), unique=True, nullable=False)
    zone_name = Column(String(255), nullable=False)
    max_weight = Column(Integer, nullable=False)
    is_available = Column(Boolean, default=True, nullable=False)


# Khởi tạo bảng tự động trong MySQL nếu chưa tồn tại
Base.metadata.create_all(bind=engine)


# Hàm khởi tạo và đóng Session kết nối an toàn cho mỗi Request (Dependency)
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# =========================================================================
# 3. PYDANTIC SCHEMAS (Xác thực dữ liệu đầu vào từ Client gửi lên)
# =========================================================================
class ParkingSlotCreate(BaseModel):
    # slot_code: Không được rỗng
    slot_code: str = Field(..., description="Mã vị trí đỗ xe (Duy nhất)")
    
    # zone_name: Không được rỗng, tối thiểu 3 ký tự
    zone_name: str = Field(..., min_length=3, description="Tên khu vực, tối thiểu 3 ký tự")
    
    # max_weight: Phải là số nguyên lớn hơn 0 (gt=0)
    max_weight: int = Field(..., gt=0, description="Tải trọng tối đa (kg), bắt buộc > 0")


# =========================================================================
# 4. HÀM CHUẨN HÓA CẤU TRÚC PHẢN HỒI (6 Trường bắt buộc)
# =========================================================================
def make_response(
    status_code: int,
    message: str,
    path: str,
    error: Optional[str] = None,
    data: Any = None
) -> dict:
    return {
        "statusCode": status_code,
        "message": message,
        "error": error,
        "data": data,
        "path": path,
        "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    }


# =========================================================================
# 5. KHỞI TẠO ĐỐI TƯỢNG FASTAPI VÀ CÁC ENDPOINTS API
# =========================================================================
app = FastAPI(title="API Quản lý Vị trí Xe Công nghệ tại Bãi đỗ")


# --- API 1: [POST] Thêm vị trí đỗ xe mới ---
@app.post("/parking-slots", status_code=status.HTTP_201_CREATED)
def create_parking_slot(
    request: Request, 
    payload: ParkingSlotCreate, 
    db: Session = Depends(get_db)
):
    # Khởi tạo thực thể từ Model ánh xạ CSDL
    new_slot = ParkingSlotModel(
        slot_code=payload.slot_code,
        zone_name=payload.zone_name,
        max_weight=payload.max_weight
    )
    
    try:
        db.add(new_slot)
        db.commit()          # Lưu vĩnh viễn vào DB
        db.refresh(new_slot) # Lấy dữ liệu mới nhất (bao gồm cả id tự sinh)
        
        # Trả về thành công 201 quy chuẩn
        return make_response(
            status_code=201,
            message="Thêm vị trí đỗ xe thành công",
            path=str(request.url.path),
            data={
                "id": new_slot.id,
                "slot_code": new_slot.slot_code,
                "zone_name": new_slot.zone_name,
                "max_weight": new_slot.max_weight,
                "is_available": new_slot.is_available
            }
        )
        
    except IntegrityError:
        db.rollback() # BẮT BUỘC: Hoàn tác khi trùng lặp trùng mã slot_code (Unique Constraint)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Mã vị trí đỗ '{payload.slot_code}' đã tồn tại trên hệ thống."
        )
    except Exception as e:
        db.rollback() # BẮT BUỘC: Hoàn tác nếu có bất kì lỗi hệ thống/nghẽn mạch nào khác
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Lỗi cơ sở dữ liệu: {str(e)}"
        )


# --- API 2: [GET] Lấy danh sách toàn bộ vị trí đỗ xe ---
@app.get("/parking-slots")
def get_all_parking_slots(request: Request, db: Session = Depends(get_db)):
    slots = db.query(ParkingSlotModel).all()
    
    data_list = [
        {
            "id": slot.id,
            "slot_code": slot.slot_code,
            "zone_name": slot.zone_name,
            "max_weight": slot.max_weight,
            "is_available": slot.is_available
        }
        for slot in slots
    ]
    
    return make_response(
        status_code=200,
        message="Lấy danh sách vị trí đỗ xe thành công",
        path=str(request.url.path),
        data=data_list
    )


# --- API 3: [GET] Lấy thông tin chi tiết một vị trí đỗ xe ---
@app.get("/parking-slots/{slot_id}")
def get_parking_slot_detail(
    slot_id: int, 
    request: Request, 
    db: Session = Depends(get_db)
):
    slot = db.query(ParkingSlotModel).filter(ParkingSlotModel.id == slot_id).first()
    
    # Nếu không tìm thấy, thực hiện bẻ luồng ngắt tiến trình báo lỗi 404
    if not slot:
        error_response = make_response(
            status_code=404,
            message="Parking slot not found",
            error="Not Found",
            path=str(request.url.path)
        )
        raise HTTPException(status_code=404, detail=error_response)
        
    return make_response(
        status_code=200,
        message="Lấy chi tiết vị trí đỗ xe thành công",
        path=str(request.url.path),
        data={
            "id": slot.id,
            "slot_code": slot.slot_code,
            "zone_name": slot.zone_name,
            "max_weight": slot.max_weight,
            "is_available": slot.is_available
        }
    )


# =========================================================================
# 6. OVERRIDE EXCEPTION HANDLER ĐỂ ĐỒNG BỘ ĐỊNH DẠNG LỖI CỦA FASTAPI
# =========================================================================
@app.exception_handler(HTTPException)
async def custom_http_exception_handler(request: Request, exc: HTTPException):
    # Nếu chi tiết lỗi truyền vào đã được định dạng sẵn cấu trúc 6 trường (như ở API chi tiết)
    if isinstance(exc.detail, dict) and "statusCode" in exc.detail:
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=exc.status_code, content=exc.detail)
    
    # Định dạng lại các lỗi HTTPException thông thường khác về chuẩn 6 trường JSON
    from fastapi.responses import JSONResponse
    error_type = "Bad Request" if exc.status_code == 400 else "Internal Server Error"
    return JSONResponse(
        status_code=exc.status_code,
        content=make_response(
            status_code=exc.status_code,
            message=str(exc.detail),
            error=error_type,
            path=str(request.url.path)
        )
    )