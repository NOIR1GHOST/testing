from fastapi import FastAPI, HTTPException, Depends, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import create_engine, Column, Integer, String
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel
from typing import Optional
import os, shutil, uuid
from datetime import datetime, timedelta

# ── Config ────────────────────────────────────────────────────────────────────
SECRET_KEY    = "nrm-secret-key-change-this-2024"
ALGORITHM     = "HS256"
TOKEN_HOURS   = 24

ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "nextride2024"   # ← change this to something private

# ── Database ──────────────────────────────────────────────────────────────────
engine       = create_engine("sqlite:///./cars.db", connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base         = declarative_base()

class CarModel(Base):
    __tablename__ = "cars"
    id      = Column(Integer, primary_key=True, index=True)
    year    = Column(String)
    make    = Column(String)
    model   = Column(String)
    details = Column(String)
    note    = Column(String, default="")
    price   = Column(String)
    status  = Column(String, default="available")
    image   = Column(String, nullable=True)
    link    = Column(String, nullable=True)

Base.metadata.create_all(bind=engine)

# Add link column if it doesn't exist yet (migration for existing databases)
with engine.connect() as conn:
    try:
        conn.execute(__import__('sqlalchemy').text("ALTER TABLE cars ADD COLUMN link TEXT"))
        conn.commit()
    except Exception:
        pass

# ── Auth ──────────────────────────────────────────────────────────────────────
pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")
bearer  = HTTPBearer()

def make_token(username: str) -> str:
    exp = datetime.utcnow() + timedelta(hours=TOKEN_HOURS)
    return jwt.encode({"sub": username, "exp": exp}, SECRET_KEY, algorithm=ALGORITHM)

def require_admin(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    try:
        payload = jwt.decode(creds.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("sub") != ADMIN_USERNAME:
            raise HTTPException(401, "Unauthorized")
    except JWTError:
        raise HTTPException(401, "Unauthorized")

# ── Seed initial inventory ────────────────────────────────────────────────────
def seed_db():
    db = SessionLocal()
    try:
        if db.query(CarModel).count() == 0:
            db.add_all([
                CarModel(year="2008", make="Hyundai", model="Santa Fe GLS",
                         details="2.7L V6 · Automatic · 118,000 mi",
                         note="Clean SUV with roof rails, power everything, and a comfortable 7-passenger interior. Great daily driver with solid reliability.",
                         price="$7,995", status="available", image="/car-1.png"),
                CarModel(year="2008", make="GMC", model="Yukon SLT",
                         details="5.3L V8 · 4WD · 142,000 mi",
                         note="Bold full-size SUV with a powerful V8, 4-wheel drive, 3rd row seating, and tow package. Great for families or hauling.",
                         price="$11,500", status="available", image="/car-2.png"),
                CarModel(year="2015", make="Ford", model="Fusion SE",
                         details="1.5L EcoBoost · Automatic · 88,000 mi",
                         note="Sharp-looking sedan with blacked-out sport wheels, fog lights, and a comfortable interior. Smooth ride with great fuel economy.",
                         price="$10,995", status="available", image="/car-3.png"),
            ])
            db.commit()
    finally:
        db.close()

seed_db()

# ── App ───────────────────────────────────────────────────────────────────────
app = FastAPI(title="Next Ride Motors API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# ── Schemas ───────────────────────────────────────────────────────────────────
class LoginReq(BaseModel):
    username: str
    password: str

class CarPatch(BaseModel):
    year:    Optional[str] = None
    make:    Optional[str] = None
    model:   Optional[str] = None
    details: Optional[str] = None
    note:    Optional[str] = None
    price:   Optional[str] = None
    status:  Optional[str] = None
    image:   Optional[str] = None
    link:    Optional[str] = None

# ── Routes ────────────────────────────────────────────────────────────────────
@app.post("/api/auth/login")
def login(req: LoginReq):
    if req.username != ADMIN_USERNAME or req.password != ADMIN_PASSWORD:
        raise HTTPException(401, "Invalid credentials")
    return {"access_token": make_token(req.username), "token_type": "bearer"}

@app.get("/api/cars")
def list_cars(db: Session = Depends(get_db)):
    return db.query(CarModel).all()

@app.post("/api/cars", dependencies=[Depends(require_admin)])
def add_car(
    year:    str = Form(...),
    make:    str = Form(...),
    model:   str = Form(...),
    details: str = Form(...),
    note:    str = Form(""),
    price:   str = Form(...),
    status:  str = Form("available"),
    link:    str = Form(""),
    image:   Optional[UploadFile] = File(None),
    db:      Session = Depends(get_db),
):
    img_path = None
    if image and image.filename:
        ext      = os.path.splitext(image.filename)[1].lower()
        fname    = f"{uuid.uuid4()}{ext}"
        fpath    = os.path.join(UPLOAD_DIR, fname)
        with open(fpath, "wb") as f:
            shutil.copyfileobj(image.file, f)
        img_path = f"/uploads/{fname}"

    car = CarModel(year=year, make=make, model=model, details=details,
                   note=note, price=price, status=status, image=img_path,
                   link=link or None)
    db.add(car)
    db.commit()
    db.refresh(car)
    return car

@app.patch("/api/cars/{car_id}", dependencies=[Depends(require_admin)])
def update_car(car_id: int, patch: CarPatch, db: Session = Depends(get_db)):
    car = db.query(CarModel).filter(CarModel.id == car_id).first()
    if not car:
        raise HTTPException(404, "Car not found")
    for k, v in patch.dict(exclude_unset=True).items():
        setattr(car, k, v)
    db.commit()
    db.refresh(car)
    return car

@app.delete("/api/cars/{car_id}", dependencies=[Depends(require_admin)])
def delete_car(car_id: int, db: Session = Depends(get_db)):
    car = db.query(CarModel).filter(CarModel.id == car_id).first()
    if not car:
        raise HTTPException(404, "Car not found")
    if car.image and car.image.startswith("/uploads/"):
        local = car.image.lstrip("/")
        if os.path.exists(local):
            os.remove(local)
    db.delete(car)
    db.commit()
    return {"ok": True}

# ── Serve website static files ────────────────────────────────────────────────
@app.get("/")
def root():
    return RedirectResponse("/index-optimized.html")

SITE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
app.mount("/", StaticFiles(directory=SITE_DIR), name="website")
